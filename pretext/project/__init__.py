import typing as t
from enum import Enum
import hashlib
import json
import logging
import multiprocessing
import shutil
import tempfile
from pathlib import Path
from functools import partial

from lxml import etree as ET  # noqa: N812

try:
    import pelican  # type: ignore
    import pelican.settings  # type: ignore

    PELICAN_NOT_INSTALLED = False
except ImportError:
    PELICAN_NOT_INSTALLED = True

from pydantic import (
    field_validator,
    model_validator,
    ConfigDict,
    HttpUrl,
    PrivateAttr,
    ValidationInfo,
)
import pydantic_xml as pxml
from pydantic_xml.element.element import SearchMode
from .xml import Executables, LegacyProject, LatexEngine, Method, PdfMethod
from . import generate
from .. import constants
from .. import core
from .. import utils
from .. import validation
from .. import types as pt  # PreTeXt types
from .. import resources
from .. import VERSION

# If we want to always spit out log messages to stdout even when this module is imported as a library, we could do so with the following two lines:
# from .. import logger
# log = logger.log

# Otherwise, we just set up the logger here to be used by the CLI.
log = logging.getLogger("ptxlogger")

# The name of the `xml:id` attribute, as lxml knows it.
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


class DivisionNumbering(str, Enum):
    # A division built on its own is numbered afresh, as if it were the whole
    # document.  The default for HTML.
    RESTART = "restart"
    # A division built on its own keeps the numbers it has in the whole document.
    DOCUMENT = "document"


class Format(str, Enum):
    HTML = "html"
    LATEX = "latex"
    PDF = "pdf"
    EPUB = "epub"
    EPUB_NOZIP = "epub_nozip"
    KINDLE = "kindle"
    BRAILLE = "braille"
    REVEALJS = "revealjs"
    BEAMER = "beamer"
    WEBWORK = "webwork"
    CUSTOM = "custom"


# Maps single-file output formats to their file extension, used when looking up
# the actual output file to generate a better deploy link.
_SINGLE_FILE_FORMAT_EXTENSIONS: t.Dict["Format", str] = {
    Format.PDF: ".pdf",
    Format.EPUB: ".epub",
    Format.KINDLE: ".epub",
    Format.BRAILLE: ".brl",
    Format.BEAMER: ".pdf",
}


# The CLI only needs one value from the publication file: the baseurl, which is
# hashed when generating qr codes.  Therefore, this class ignores the vast
# majority of a publication file's contents, loading and validating only that.
# The managed directories are read by core (see `Target._managed_directories`):
# as of 2026-07-30 the external directory is declared in `docinfo`, and the
# publication file's `source/directories/@generated` is optional.
class PublicationSubset(
    pxml.BaseXmlModel, tag="publication", search_mode=SearchMode.UNORDERED
):
    baseurl: t.Optional[str] = pxml.wrapped(
        "html/baseurl", pxml.attr(name="href", default=None)
    )


class BrailleMode(str, Enum):
    EMBOSS = "emboss"
    ELECTRONIC = "electronic"


class Compression(str, Enum):
    ZIP = "zip"
    SCORM = "scorm"


# This class defines the possibilities of the `Target.platform`` attribute.
class Platform(str, Enum):
    # A typical HTML build, meant for self-hosting with no server configuration, features, or assumptions.
    WEB = "web"
    # Build output meant for hosting on a Runestone server.
    RUNESTONE = "runestone"


# Author can specify a method for asymptote generation.
class AsyMethod(str, Enum):
    LOCAL = "local"
    SERVER = "server"


# See `Target.server`.
class ServerName(str, Enum):
    SAGE = "sage"
    # Short for Asymptote.
    ASY = "asy"
    # Possible servers to add: Jing, WeBWorK.


# Allow the author to specify a server instead of a local executable for asset generation. See `Target.server`.
class Server(pxml.BaseXmlModel, tag="server"):
    model_config = ConfigDict(extra="forbid")
    name: ServerName = pxml.attr()
    url: HttpUrl = pxml.attr()


class Target(pxml.BaseXmlModel, tag="target", search_mode=SearchMode.UNORDERED):
    """
    Representation of a target for a PreTeXt project: a specific
    build targeting a format such as HTML, LaTeX, etc.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    # Provide access to the containing project.
    _project: "Project" = PrivateAttr()
    # These two attribute are required; everything else is optional.
    name: str = pxml.attr()
    format: Format = pxml.attr()
    # These attributes have simple validators.
    #
    # A path to the root source for this target, relative to the project's `source` path.
    source: Path = pxml.attr(default=Path("main.ptx"))
    # Cache of assembled "version only" source element.
    _source_element: t.Optional[ET._Element] = None
    # Cache of the (generated, external) managed directories.  Core reads the
    # external directory from the source, which means an xinclude-processing
    # parse, so it is worth doing only once per target.
    _managed_dirs: t.Optional[t.Tuple[Path, t.Optional[Path]]] = None
    # Whether the warn-only schema check has already run for this target, so a
    # build doesn't repeat it when it generates assets.
    _schema_checked: bool = False
    # The `xml:id` of the one division this target builds, in place of its
    # whole source.  Never set from a manifest: a target with `divisions`
    # makes a copy of itself for each division it selects, and sets this on
    # the copy (see `_piece_target`).
    _division: t.Optional[str] = None
    # Whether this target has already said that building divisions as PDF or
    # LaTeX is a draft (see `_warn_if_division_draft`).
    _division_draft_warned: bool = False
    # Cache of assembled with assembly-ids.
    _source_element_with_ids: t.Optional[ET._Element] = None
    # A path to the publication file for this target, relative to the project's `publication` path. This is mostly validated by `post_validate`.
    publication: Path = pxml.attr(default=None)
    # `method` is the route a `pdf` target takes to its PDF: `latex` (the
    # default) compiles an assembled LaTeX document, `fo` renders XSL-FO with
    # Apache FOP.  Meaningful only for `format="pdf"`.
    method: t.Optional[Method] = pxml.attr(name="method", default=None)
    # `latex_engine` compiles `latex-image` assets, for every format, and is
    # also the engine for the `latex` route's document.  It defaults to `None`
    # rather than to xelatex so that `method_validator` can tell an explicit
    # choice from silence; it is never `None` once validation has run.
    latex_engine: t.Optional[LatexEngine] = pxml.attr(name="latex-engine", default=None)
    # Deprecated: `pdf_method` conflated the route to the PDF with the engine
    # that compiles it.  Still parsed, and folded into `method` plus
    # `latex_engine` by `method_validator` below.
    pdf_method: t.Optional[PdfMethod] = pxml.attr(name="pdf-method", default=None)
    # The engine that compiles the assembled document, as opposed to the one
    # that compiles `latex-image` assets.  The two differ only when a
    # deprecated `pdf-method` named an engine other than `latex-engine`, a
    # split that predates `method` and is preserved rather than silently
    # changed.  Resolved by `method_validator`.
    _document_engine: LatexEngine = PrivateAttr(default=LatexEngine.XELATEX)
    # Flag to indicate whether to include LaTeX source files in the output directory when building a PDF target.
    latex_source: t.Optional[str] = pxml.attr(name="latex-source", default=None)

    @field_validator("latex_source")
    @classmethod
    def latex_source_validator(cls, v: t.Optional[str]) -> bool:
        if v is None:
            return False
        return v.lower() != "no"

    # Resolve `method` and `latex_engine`, folding in a deprecated `pdf-method`.
    @model_validator(mode="after")
    def method_validator(self) -> "Target":
        # A `pdf-method` carries a route and an engine at once.  Unpack it into
        # whichever of the two the author has not stated directly, so that a
        # manifest mixing old and new attributes takes the new ones.
        legacy_engine: t.Optional[LatexEngine] = None
        if self.pdf_method is not None:
            if self.pdf_method == PdfMethod.PDF_FO:
                legacy_method = Method.FO
                replacement = 'method="fo"'
            else:
                legacy_method = Method.LATEX
                legacy_engine = LatexEngine(self.pdf_method.value)
                replacement = (
                    f'method="latex" with latex-engine="{legacy_engine.value}"'
                )
            log.warning(
                f'Target "{self.name}" uses pdf-method="{self.pdf_method.value}", which is deprecated. '
                f"Use {replacement} instead."
            )
            if self.method is None:
                self.method = legacy_method
            elif self.method != legacy_method:
                log.warning(
                    f'Target "{self.name}" sets both method="{self.method.value}" and '
                    f'pdf-method="{self.pdf_method.value}", which disagree.  Using method="{self.method.value}".'
                )
        if self.method is None:
            self.method = Method.LATEX
        if self.latex_engine is None:
            self.latex_engine = LatexEngine.XELATEX
        # A `pdf-method` named the document's engine only; `latex-engine` went
        # on compiling the images.  Keep that split for manifests that set both.
        self._document_engine = (
            legacy_engine if legacy_engine is not None else self.latex_engine
        )
        if self.method == Method.FO and self.format != Format.PDF:
            raise ValueError(
                f'Target "{self.name}" has format "{self.format.value}", which does not support '
                'method="fo".  Only format="pdf" can be built through XSL-FO.'
            )
        if self.division_numbering is not None and self.divisions is None:
            raise ValueError(
                f'Target "{self.name}" has "division-numbering", which says how the divisions '
                'named by "divisions" are numbered, but it has no "divisions".'
            )
        if self.divisions is not None:
            if (
                self.format not in (Format.PDF, Format.LATEX, Format.HTML)
                or self.method == Method.FO
                or self.platform == Platform.RUNESTONE
            ):
                raise ValueError(
                    f'Target "{self.name}" has "divisions", to build divisions of its source as '
                    'documents of their own, which is only supported for format="html" (but not '
                    'on the Runestone platform), format="latex", and format="pdf" with method="latex".'
                )
            if self.is_standalone():
                raise ValueError(
                    f'Target "{self.name}" is standalone, so it cannot have "divisions".'
                )
            if (
                self.division_numbering == DivisionNumbering.RESTART
                and self.format != Format.HTML
            ):
                raise ValueError(
                    f'Target "{self.name}" has division-numbering="restart", which is only '
                    'supported for format="html".'
                )
            if (
                self.output_filename is not None
                and not self.output_filename.lower().endswith(".zip")
            ):
                raise ValueError(
                    f'Target "{self.name}" has "divisions", so its "output-filename" names a zip '
                    f'file of all the outputs, and must end in ".zip" (not "{self.output_filename}").'
                )
        return self

    braille_mode: BrailleMode = pxml.attr(
        name="braille-mode", default=BrailleMode.EMBOSS
    )
    stringparams: t.Dict[str, str] = pxml.element(default={})

    # Specify whether this target should be included in a deployment
    deploy: t.Optional[str] = pxml.attr(name="deploy", default=None)
    # A non-default path to the subdirectory of your deployment where this target will live.
    deploy_dir: t.Optional[Path] = pxml.attr(name="deploy-dir", default=None)

    # Case-check different combos of `deploy` / `deploy-dir`
    def to_deploy(self) -> bool:
        deploy = self.deploy
        if deploy is None:
            # didn't specify `deploy`, so deploy iff there's a `deploy_dir`
            return self.deploy_dir is not None
        else:
            # specified `deploy` attr, so deploy iff choice isn't "no"
            return deploy.lower() != "no"

    # The divisions of the source (a `section`, a `worksheet`, ...) that this
    # target builds, each as a document of its own, in place of the whole
    # source.  A list of words separated by spaces.  A word that is a kind of
    # division (see `utils.STANDALONE_DIVISIONS`) selects every division of
    # that kind that has an `xml:id`; any other word is the `xml:id` of one
    # division.  A `#` before a word makes it an `xml:id` whatever it is, for
    # the rare `xml:id` that is also the name of a kind.
    #
    # The target always makes a set of outputs, even for one division: each
    # is named for its division's `xml:id` (a directory of that name, for
    # HTML that is not compressed).  An `output_filename`, which must end in
    # `.zip`, names one zip file gathering them all.  How a division is
    # numbered is up to `division_numbering`.
    #
    # The supported use is the `html` format (not on Runestone), above all
    # with `compression="scorm"`.  The `pdf` (by the `latex` method) and
    # `latex` formats are accepted too, but as an unfinished draft that is
    # on hold: see `_warn_if_division_draft` and `docs/subset-build-roadmap.md`.
    divisions: t.Optional[str] = pxml.attr(name="divisions", default=None)
    # How each division built by `divisions` is numbered.  `restart`, the
    # default for the `html` format, numbers it afresh, as if it were the
    # whole document: the division itself has no number, divisions inside
    # it count from 1, and its first table is "Table 1".  `document` keeps
    # the numbers it has in the whole document: "Table 5.3.1", or "Table 7"
    # where the document is numbered straight through.  Either way, a
    # cross-reference that leaves the division shows the target's number in
    # the whole document.  The `pdf` and `latex` formats can only keep the
    # document's numbers, so that is their default.  See `_restart_numbering`.
    division_numbering: t.Optional[DivisionNumbering] = pxml.attr(
        name="division-numbering", default=None
    )

    # Specify whether this target is intended for standalone building
    standalone: t.Optional[str] = pxml.attr(name="standalone", default=None)

    # Check whether a target is standalone
    def is_standalone(self) -> bool:
        standalone = self.standalone
        if standalone is None:
            return False
        return standalone.lower() != "no"

    # These attributes have complex validators.
    # Note that in each case, since we may not have validated the properties we refer to in values, we should use `values.get` instead of `values[]`.
    #
    # The platform; only valid for an HTML target. See `Platform`. Define this before the other complex validators, since several depend on this value being set.
    platform: t.Optional[Platform] = pxml.attr(
        default=None,
        # Always run this, so we can provide a non-optional value for an HTML target.
        validate_default=True,
    )

    @field_validator("platform")
    @classmethod
    def platform_validator(
        cls, v: t.Optional[Platform], info: ValidationInfo
    ) -> t.Optional[Platform]:
        if info.data.get("format") == Format.HTML:
            # For the HTML format, default to the web platform.
            if v is None:
                return Platform.WEB
        else:
            if v is not None:
                raise ValueError(
                    "Only the HTML format supports the platform attribute."
                )
        return v

    # We validate compression before output_filename to use its value to check if we can have an output_filename.
    compression: t.Optional[Compression] = pxml.attr(default=None)

    # Compression is only supported for HTML and WeBWorK formats.
    # TODO: add support for revealjs when core supports it.
    @field_validator("compression")
    @classmethod
    def compression_validator(
        cls, v: t.Optional[Compression], info: ValidationInfo
    ) -> t.Optional[Compression]:
        if (
            info.data.get("format") not in (Format.HTML, Format.WEBWORK)
            and v is not None
        ):
            raise ValueError("Only the HTML and WeBWorK formats support compression.")
        if (
            info.data.get("format") == Format.HTML
            and info.data.get("platform") == Platform.RUNESTONE
        ):
            raise ValueError(
                "The HTML format for the Runestone platform does not allow compression."
            )
        return v

    # A path to the output directory for this target, relative to the project's `output` path.
    output_dir: t.Optional[Path] = pxml.attr(
        name="output-dir",
        default=None,
        # Make the default value for output be `self.name`. Specifying a `default_factory` won't work, since it's a `@classmethod`. So, use a validator (which has access to the object), replacing `None` with `self.name`.
        validate_default=True,
    )

    @field_validator(
        "output_dir",
        # Run this before Pydantic's validation, since the default value isn't allowed.
        mode="before",
    )
    @classmethod
    def output_dir_validator(
        cls, v: t.Optional[Path], info: ValidationInfo
    ) -> t.Optional[Path]:
        # When the format is Runestone, this is overwritten in `post_validate`. Make sure it's not specified.
        if (
            info.data.get("format") == Format.HTML
            and info.data.get("platform") == Platform.RUNESTONE
            and v is not None
        ):
            raise ValueError("The Runestone format's output-dir must not be specified.")
        if (
            v is None
            and info.data.get("standalone") is not None
            and info.data.get("standalone") != "no"
        ):
            # If we have a standalone target with no output-dir specified, leave it as None.
            return None
        return (
            # If the `name` isn't set, then we can't build a valid `output_dir`. However, we want to avoid issuing two validation errors in this case, so supply a dummy name instead, since this name will never be used (this Target won't validate).
            Path(v)
            if v is not None
            else Path(info.data.get("name", "no-name-provided"))
        )

    # A path to the output filename for this target, relative to the `output_dir`. The HTML target cannot specify this (since the HTML output is a directory of files, not a single file.)
    output_filename: t.Optional[str] = pxml.attr(
        name="output-filename", default=None, validate_default=True
    )

    @field_validator("output_filename")
    @classmethod
    def output_filename_validator(
        cls, v: t.Optional[str], info: ValidationInfo
    ) -> t.Optional[str]:
        # See if `output-filename` is allowed.
        if v is not None:
            # uncompressed WeBWorK always produces multiple files, so `output-filename` makes no sense.
            if (
                info.data.get("format") == Format.WEBWORK
                and info.data.get("compression") is None
            ):
                raise ValueError(
                    "The output-filename must not be present when the format is  Webwork."
                )
            # For the HTML format, non-zipped or Runestone output produces multiple files.
            # A target with `divisions` is the exception: its `output-filename` names
            # a zip of all its outputs, whatever they are.
            if (
                info.data.get("format") == Format.HTML
                and info.data.get("divisions") is None
                and (
                    info.data.get("platform") == Platform.RUNESTONE
                    or info.data.get("compression") is None
                )
            ):
                raise ValueError(
                    "The output-filename must not be present when the format is HTML."
                )

        # Verify that this is just a file name, without any prefixed path.
        assert v is None or Path(v).name == v
        return v

    # The method for generating asymptote files. Overrides the project's `asy_method` if specified.
    asy_method: t.Optional[AsyMethod] = pxml.attr(name="asy-method", default=None)

    # See `Server`. Each server name (`sage`, `asy`) may be specified only once. If specified, the CLI will use the server for asset generation instead of a local executable, unless @asy-method is set to "local". Settings for a given server name here override settings at the project level.
    server: t.List[Server] = pxml.element(default=[])

    @field_validator("server")
    @classmethod
    def server_validator(cls, v: t.List[Server]) -> t.List[Server]:
        # Ensure the names are unique.
        if len(set([server.name for server in v])) != len(v):
            raise ValueError("Server names must not be repeated.")
        return v

    # A path to custom XSL for this target, relative to the project's `xsl` path.
    xsl: t.Optional[Path] = pxml.attr(default=None)

    # If the `format == Format.CUSTOM`, then `xsl` must be defined.
    @field_validator("xsl")
    @classmethod
    def xsl_validator(
        cls, v: t.Optional[Path], info: ValidationInfo
    ) -> t.Optional[Path]:
        if v is None and info.data.get("format") == Format.CUSTOM:
            raise ValueError("A custom format requires a value for xsl.")
        return v

    # Allow specifying `_project` in the constructor. (Since it's private, pydantic ignores it by default).
    def __init__(self, **kwargs: t.Any):
        super().__init__(**kwargs)
        if "_project" in kwargs:
            self._project = kwargs["_project"]
            # Since we now have the project, perform validation.
            self.post_validate()

    # Perform validation which requires the parent `Project` object. This can't be placed in a Pydantic validator, since `self._project` isn't set until after validation finishes. So, this must be manually called after that's done.
    def post_validate(self) -> None:
        # If no publication file is specified, assume either `publication.ptx` (if it exists) or the CLI's template `publication.ptx` (which always exists). If a publication file is specified, ensure that it exists.
        #
        # Select a default publication file if it's not provided.
        if self.publication is None:
            self.publication = Path("publication.ptx")
            # If this publication file doesn't exist, ...
            if not self.publication_abspath().exists():
                # ... then use the CLI's built-in template file.
                if self.is_standalone():
                    # If the project is standalone, use the publication file for standalone projects.
                    self.publication = (
                        resources.resource_base_path() / "publication.ptx"
                    )
                else:
                    self.publication = (
                        resources.resource_base_path() / "templates" / "publication.ptx"
                    )
                # I didn't understand the todo below, but the above seems to fix it.
                # TODO: this is wrong, since the returned path is only valid inside the context manager. Instead, need to enter the context here, then exit it when this class is deleted (also problematic).
                # with resource_base_path() / "templates" / "publication.ptx" as self.publication:
                # pass
        # Otherwise, verify that the provided publication file exists. TODO: It is silly to check that all publication files exist.  We warn when they don't.  If the target we are calling has a non-existent publication file, then that error will be caught anyway.
        else:
            p_full = self.publication_abspath()
            if not p_full.exists():
                log.warning(
                    f'The target "{self.name}" has a specified publication file that does not exist: {p_full}'
                )
        # Pass `Project.asy_method` to `Target.asy_method` if it's not specified.
        self.asy_method = self.asy_method or self._project.asy_method

        # Merge `Project.server` with `self.server`; entries in `self.server` take precedence.
        self_server_names = [server.name for server in self.server]
        for server in self._project.server:
            if server.name not in self_server_names:
                self.server.append(server)

        # NB as of 2025-04-08, we are no longer setting the output directory automatically for
        # Runestone targets.  This must be managed by the project.ptx file or by a client script.
        # Check history here for how that was done.

    def source_abspath(self) -> Path:
        return self._project.source_abspath() / self.source

    def original_source_element(self) -> ET._Element:
        """
        Returns the root element of the original source document without running through pretext assembly.
        """
        source_doc = ET.parse(self.source_abspath())
        for _ in range(25):
            source_doc.xinclude()
        return source_doc.getroot()

    def source_element(self) -> ET._Element:
        """
        Returns the root element for the assembled source, after processing with the "version-only" assembly.
        Caches the result for future calls.
        """
        if self._source_element is None:

            log.debug(
                f"Parsing source element for target {self.name}",
            )
            self._source_element = core.assembly_internal(
                xml=self.source_abspath(),
                pub_file=self.publication_abspath().as_posix(),
                stringparams=self.stringparams.copy(),
                method="version",
            ).getroot()
        else:
            log.debug(f"Using cached source_element for target {self.name}")
        return self._source_element

    def check_schema(self) -> None:
        """
        Warn (once per target) if the assembled source has schema errors, pointing
        at the log file rather than filling the terminal. Never raises: a missing
        jing, or an invalid document, must not stop a build.
        """
        if self._schema_checked:
            return
        self._schema_checked = True
        utils.warn_on_schema_errors(self.source_element(), self._project.logs_abspath())

    def source_element_with_ids(self) -> ET._Element:
        """
        Returns the root element for the assembled source, after processing with assembly-id method. Caches the result for future calls.
        """
        if self._source_element_with_ids is None:
            log.debug(
                f"Parsing source element with assembly ids for target {self.name}",
            )
            self._source_element_with_ids = core.assembly_internal(
                xml=self.source_abspath(),
                pub_file=self.publication_abspath().as_posix(),
                stringparams=self.stringparams.copy(),
                method="assembly-id",
            ).getroot()
        else:
            log.debug(f"Using cached source_element_with_ids for target {self.name}")
        return self._source_element_with_ids

    def publication_abspath(self) -> Path:
        return self._project.publication_abspath() / self.publication

    def publication_csl_settings(self) -> t.Tuple[t.Optional[str], t.Optional[str]]:
        """
        The journal name and the CSL style named in the publication file,
        either of which may be absent.  Between them they decide whether
        references and citations are rendered by CSL at all, and which
        style does it.

        Read from the publication file directly: answering from there
        saves a publisher variable report -- a full XSL pass over the
        source -- on every build that could not possibly need one.
        """
        try:
            publication = ET.parse(self.publication_abspath())
        except Exception:
            # a malformed publication file is reported, loudly, elsewhere
            return (None, None)

        def first(xpath: str) -> t.Optional[str]:
            values = publication.xpath(xpath)
            assert isinstance(values, t.List)
            value = str(values[0]).strip() if values else ""
            return value or None

        return (
            first("/publication/common/journal/@name"),
            first("/publication/common/citation-stylesheet-language/@style"),
        )

    def publication_visibility(self) -> t.Optional[str]:
        """
        The publisher's choice of visibility to search engines for the HTML
        output (`/publication/html/@visibility`): `public` invites search
        engines and other crawlers to index its pages and follow their links,
        `unlisted` asks them to not, and None means no choice was made.  Core
        puts that instruction on every page it writes; the CLI repeats it on
        the landing site it generates for a deployment.
        """
        try:
            publication = ET.parse(self.publication_abspath())
        except Exception:
            # a malformed publication file is reported, loudly, elsewhere
            return None
        values = publication.xpath("/publication/html/@visibility")
        assert isinstance(values, t.List)
        value = str(values[0]).strip() if values else ""
        # core ignores any other value, so the CLI does too
        return value if value in ("public", "unlisted") else None

    def journal_csl_style(self, journal: str) -> t.Optional[str]:
        """
        The CSL style a journal supplies, from core's list of supported
        journals, or None for a journal without one (or an unknown one).
        Journal codes are matched regardless of case, as core does.
        """
        journals_xml = (
            resources.resource_base_path() / "core" / "journals" / "journals.xml"
        )
        try:
            journals = ET.parse(journals_xml)
        except Exception as e:
            log.debug(f"Unable to read the list of journals: {e}", exc_info=True)
            return None
        styles = journals.xpath(
            "/ptx-journals/journal[code = $code]/citation-stylesheet-language/@style",
            code=journal.lower(),
        )
        assert isinstance(styles, t.List)
        return str(styles[0]) if styles else None

    def publication_uses_csl(self) -> bool:
        """
        Whether the publication file opts into CSL styles for references
        and citations, by naming a style outright or a journal that
        supplies one.
        """
        journal, csl_style = self.publication_csl_settings()
        if csl_style is not None:
            return True
        return journal is not None and self.journal_csl_style(journal) is not None

    def output_dir_abspath(self) -> Path:
        if self.is_standalone() and self.output_dir is None:
            if self.format == Format.PDF or self.compression == Compression.SCORM:
                # When the output is a single file, use the source abspath() as the output directory.
                return self.source_abspath().parent
            # Otherwise use "filename_targetname" as the output directory.
            return (
                self.source_abspath().parent
                / f"{self.source_abspath().stem}_{self.name}"
            )
        assert self.output_dir is not None
        return self._project.output_dir_abspath() / self.output_dir

    def output_dir_relpath(self) -> Path:
        if self.output_dir is None:
            return self.output_dir_abspath()
        return self._project.output_dir / self.output_dir

    def deploy_dir_path(self) -> Path:
        if self.deploy_dir is None:
            return Path(self.name)
        return self.deploy_dir

    def deploy_dir_abspath(self) -> Path:
        return self._project.stage_abspath() / self.deploy_dir_path()

    def deploy_dir_relpath(self) -> Path:
        return self._project.stage / self.deploy_dir_path()

    def deploy_path(self) -> Path:
        if self.output_filename is not None:
            return self.deploy_dir_path() / self.output_filename
        # For single-file output formats, look for the actual output file in
        # the output directory to create a better link in the pelican-generated site.
        ext = _SINGLE_FILE_FORMAT_EXTENSIONS.get(self.format)
        if ext is not None:
            output_dir = self.output_dir_abspath()
            if output_dir.exists():
                gen = output_dir.glob(f"*{ext}")
                first = next(gen, None)
                if first is not None and next(gen, None) is None:
                    return self.deploy_dir_path() / first.name
        return self.deploy_dir_path()

    def xsl_abspath(self) -> t.Optional[Path]:
        if self.xsl is None:
            return None
        return self._project.xsl_abspath() / self.xsl

    def generated_cache_abspath(self) -> Path:
        return self._project.generated_cache_abspath()

    def _read_publication_file_subset(self) -> PublicationSubset:
        p_et = ET.parse(self.publication_abspath())
        p_et.xinclude()
        p_bytes = ET.tostring(p_et)
        return PublicationSubset.from_xml(p_bytes)

    def _managed_directories(self) -> t.Tuple[Path, t.Optional[Path]]:
        """
        The (generated, external) managed directories, in absolute form, as core
        reads them.  `external` is None when the project declares no external
        directory at all.

        Core is the single authority on where these directories are: the
        external one is a property of the source (`directories/@external` within
        `docinfo`, with the deprecated publication file entry still honored, and
        warned about, while the docinfo is silent), while the generated one
        comes from the publication file and falls back to `generated` beside the
        source.  Core also enforces the ownership rule that matters to us here:
        the author-owned external directory must exist when declared, whereas
        the machine-owned generated directory need not, since creating it is the
        CLI's job.  A declared external directory that is missing therefore
        raises, and since both paths come from the one call, that raise reaches
        `generated_dir_abspath` too: a mistyped directory stops the CLI at the
        first command that needs either one, which is where the author can still
        act on it.
        """
        if self._managed_dirs is None:
            generated, external = core.get_managed_directories(
                self.source_abspath(), self.publication_abspath().as_posix()
            )
            # Core normalizes but does not resolve; `Project.abspath()` is fully
            # resolved, and `clean_assets` compares the two.
            self._managed_dirs = (
                Path(generated).resolve(),
                None if external is None else Path(external).resolve(),
            )
        return self._managed_dirs

    def external_dir_abspath(self) -> t.Optional[Path]:
        return self._managed_directories()[1]

    def generated_dir_abspath(self) -> Path:
        return self._managed_directories()[0]

    def asset_tables(self) -> t.Tuple[t.List[str], t.Dict[str, t.List[str]]]:
        """Which asset types this target needs, and the formats to build them in.

        Both are usually keyed by output format alone, but the XSL-FO route to
        a PDF is the one case where *how* a format is built changes *which*
        assets it needs: it embeds SVG rather than PDF, and has no LaTeX pass
        to compile `latex-image` inline.  Hence the pair is keyed by (format,
        method), with `constants.*_FO` supplying the FO route's overrides.

        The format table is returned as a copy: callers overwrite entries when
        `--all-formats` is requested, which would otherwise mutate the
        module-level constant and leak into every later target of that format.
        """
        if self.method == Method.FO:
            return constants.ASSETS_BY_FORMAT_FO, dict(constants.ASSET_FORMATS_FO)
        return (
            constants.ASSETS_BY_FORMAT[self.format],
            dict(constants.ASSET_FORMATS[self.format]),
        )

    def ensure_asset_directories(self, asset: t.Optional[str] = None) -> None:
        # Only the generated directory is ours to create.  The external
        # directory holds files the author supplies, so core is left to object
        # when a declared one is missing: that way a mistyped path is reported
        # as the error it is, rather than silently becoming an empty directory.
        # An author with no external assets should drop the attribute entirely.
        self.generated_dir_abspath().mkdir(parents=True, exist_ok=True)
        if asset is not None:
            # make directories for each asset type that would be generated from "asset":
            for asset_dir in constants.ASSET_TO_DIR[asset]:
                (self.generated_dir_abspath() / asset_dir).mkdir(
                    parents=True, exist_ok=True
                )

    def ensure_output_directory(self) -> None:
        log.debug(
            f"Ensuring output directory for {self.name}: {self.output_dir_abspath()}"
        )
        self.output_dir_abspath().mkdir(parents=True, exist_ok=True)

    def load_asset_table(self) -> pt.AssetTable:
        """
        Loads the asset table from a json file in the generated assets directory
        based on the target name.
        """
        try:
            with open(
                self.generated_cache_abspath() / f".{self.name}_assets.json", "r"
            ) as f:
                return json.load(f)
        except Exception:
            return {}

    def generate_asset_table(self) -> pt.AssetTable:
        """
        Returns a hash table (dictionary) with keys the asset types present in the current target's *assembled* source, each with value a hash of all the assets of that type.
        ex: {latex-image: <hash>, asymptote: <hash>}.

        NOTE: This is a change in behavior starting in 2.13; previously the keys were dictionaries mapping xml:id's to hashes of individual assets.
        """
        asset_hash_dict: pt.AssetTable = {}
        ns = {"pf": "https://prefigure.org"}
        for asset in constants.ASSET_TO_XPATH.keys():
            # everything else can be updated individually.
            # get all the nodes for the asset attribute (using assembled source)
            source_assets = self.source_element().xpath(
                constants.ASSET_TO_XPATH[asset], namespaces=ns
            )
            assert isinstance(source_assets, t.List)
            if len(source_assets) == 0:
                # Only generate a hash if there are actually assets of this type in the source
                continue
            # We will have a dictionary of id's that we will get their own hash:
            # asset_hash_dict[asset] = {}
            hash = hashlib.sha256()
            for node in source_assets:
                assert isinstance(node, ET._Element)
                hash.update(ET.tostring(node))
            # For QR codes, we also hash the base URL, if it exists.
            if asset == "qrcode":
                base_url = self._read_publication_file_subset().baseurl
                if base_url is not None:
                    hash.update(base_url.encode("utf-8"))
            # For dynamic substitutions, the values come from the setup code, so
            # we hash it too. (It can't go in the xpath, since a setup alone
            # doesn't require the substitutions file.)
            if asset == "dynamic-subs":
                setups = self.source_element().xpath(".//setup")
                assert isinstance(setups, t.List)
                for node in setups:
                    assert isinstance(node, ET._Element)
                    hash.update(ET.tostring(node))
            # For references, the style is as much an input as the
            # bibliography itself: changing journals must regenerate.  Both
            # publication file entries are hashed, since either can pick the
            # style.  (A style that changes inside core, for a journal whose
            # name stays put, is caught instead by the assembly-time check
            # against the style stamped on the generated file.)
            if asset == "references":
                for setting in self.publication_csl_settings():
                    if setting is not None:
                        hash.update(setting.encode("utf-8"))
            # Finally, we store the hash as a string in the dictionary.
            asset_hash_dict[asset] = hash.hexdigest()
        return asset_hash_dict

    def save_asset_table(self, asset_table: pt.AssetTable) -> None:
        """
        Saves the asset_table to a json file in the generated assets directory
        based on the target name.
        """
        asset_table_file = self.generated_cache_abspath() / f".{self.name}_assets.json"
        with utils.atomic_write(asset_table_file) as tmp_path:
            with open(tmp_path, "w") as f:
                json.dump(asset_table, f)

    def ensure_myopenmath_xml(self, clean_tmp_dirs: bool = True) -> None:
        """
        Ensures that the myopenmath xml files are present if the source contains myopenmath exercises.  Needed to generate other "static" assets and targets.
        """
        if self.source_element().xpath(".//myopenmath/@problem"):
            mom_prob_nums = self.source_element().xpath(".//myopenmath/@problem")
            assert isinstance(mom_prob_nums, t.List)
            if not (self.generated_dir_abspath() / "problems").exists():
                log.debug("MyOpenMath directory does not exist, creating")
                (self.generated_dir_abspath() / "problems").mkdir(
                    parents=True, exist_ok=True
                )
            else:
                log.debug("MyOpenMath directory exists, not creating")

            for prob_num in mom_prob_nums:
                assert isinstance(prob_num, str)
                log.debug(f"Checking for MyOpenMath problem {prob_num}")
                if not (
                    self.generated_dir_abspath() / "problems" / f"mom-{prob_num}.xml"
                ).exists():
                    log.debug(
                        f"MyOpenMath problem {prob_num} does not exist, generating"
                    )
                    self.generate_assets(
                        requested_asset_types=["myopenmath"],
                        only_changed=False,
                        clean_tmp_dirs=clean_tmp_dirs,
                    )
                    # Only need to generate once a single missing file is discovered.
                    break
        else:
            log.debug("Source does not contain myopenmath problems")

    def ensure_webwork_reps(self, clean_tmp_dirs: bool = True) -> None:
        """
        Ensures that the webwork representation file is present if the source contains webwork problems.  This is needed to build or generate other assets.
        """
        # NB: need to include `text()` as well as `@copy|@source|*` in the xpath, since some webwork problems are only included as text/pg source.
        if self.source_element().xpath(".//webwork[@copy|@source|*|text()]"):
            log.debug("Source contains webwork problems")
            # Get list of all assembly-ids for webwork (this will be the assembly-id of the parent of the webwork element).
            # NB: assembly stamps the id in the "pi" (PreTeXt internal) namespace, so the xpath must be namespace-aware.
            pi_ns = {"pi": "http://pretextbook.org/2020/pretext/internal"}
            webwork_assembly_ids = self.source_element_with_ids().xpath(
                ".//webwork[@copy|@source|*|text()]/parent::*/@pi:assembly-id",
                namespaces=pi_ns,
            )
            assert isinstance(webwork_assembly_ids, list)
            for id in webwork_assembly_ids:
                assert isinstance(id, str)
                filename = id + ".xml"
                reps_dir = self.generated_dir_abspath() / "webwork" / "representations"
                if not (reps_dir / filename).exists():
                    log.debug(
                        f'At least one WeBWorK representation file (for webwork problem with id "{id}") does not exist, generating'
                    )
                    self.generate_assets(
                        requested_asset_types=["webwork"],
                        only_changed=False,
                        clean_tmp_dirs=clean_tmp_dirs,
                    )
                    break
            else:
                log.debug(
                    "All WeBWorK representation files already exist, not generating"
                )
        else:
            log.debug("Source does not contain webwork problems")

    def ensure_play_button(self) -> None:
        try:
            core.play_button(dest_dir=(self.generated_dir_abspath() / "play-button"))
            log.debug("Play button generated")
        except Exception as e:
            log.warning(f"Failed to generate play button: {e}")

    def clean_output(self) -> None:
        # refuse to clean if output is not a subdirectory of the project or contains source/publication
        if self._project.abspath() not in self.output_dir_abspath().parents:
            log.warning(
                "Refusing to clean output directory that isn't a proper subdirectory of the project."
            )
        # handle request to clean directory that does not exist
        elif not self.output_dir_abspath().exists():
            log.warning(
                f"Directory {self.output_dir_abspath()} already does not exist, nothing to clean."
            )
        # destroy the output directory
        else:
            log.warning(
                f"Destroying directory {self.output_dir_abspath()} to clean previously built files."
            )
            shutil.rmtree(self.output_dir_abspath())

    def clean_assets(self) -> None:
        for asset_dir in [self.generated_dir_abspath(), self.generated_cache_abspath()]:
            # refuse to clean if generated is not a subdirectory of the project
            if self._project.abspath() not in asset_dir.parents:
                log.warning(
                    "Refusing to clean generated directory that isn't a proper subdirectory of the project."
                )
            # handle request to clean directory that does not exist
            elif not asset_dir.exists():
                log.warning(
                    f"Directory {asset_dir} already does not exist, nothing to clean."
                )
            # destroy the generated directory
            else:
                log.warning(
                    f"Destroying directory {asset_dir} to clean previously built assets."
                )
                shutil.rmtree(asset_dir)

    def build_theme(self) -> None:
        """
        Builds or copies the theme for an HTML-formatted target.
        """
        # if the format of target is not HTML, do nothing with a warning.
        if self.format != Format.HTML:
            log.warning(
                f"Theme building is only supported for HTML targets, not {self.format}."
            )
            return
        # Call the core function to build and/or copy the theme to the output folder
        log.info(f"Building theme for target '{self.name}'")
        utils.ensure_css_node_modules()
        pub_vars = core.get_publisher_variable_report(
            self.source_abspath(),
            self.publication_abspath().as_posix(),
            self.stringparams,
        )
        core.build_or_copy_theme(
            xml=self.source_abspath(),
            pub_var_dict=pub_vars,
            tmp_dir=self.output_dir_abspath().as_posix(),
        )
        log.info(f"Theme built for target '{self.name}'")

    # Not named `validate`: that would shadow pydantic's own (deprecated)
    # `BaseModel.validate` classmethod.
    def validate_source(
        self,
        method: str = "local",
        dest_dir: t.Optional[Path] = None,
        engine: str = "jing",
        report_form: str = "full",
    ) -> t.Optional[validation.ValidationResult]:
        """
        Validate the source with core's `validate`, which consolidates the RELAX-NG
        messages from jing with those of the "validation-plus" stylesheet into one
        report, and deposits the assembled source its line numbers refer to.

        Core checks the source against both schemas. A message from the development
        schema is a genuine problem; a construct that only the production schema
        rejects is experimental -- not an error, but markup that may change without
        a deprecation cycle -- and is surveyed in its own section of the report.

        `method` is core's, and says where the jing runs happen: "local" (an
        installed jing) or "server" (jing as a remote service).

        `report_form` is core's shape for the report: "full" (locations, excerpts,
        and explanations, meant for an author) or "terse" (one tab-separated
        message per line, meant for a program).

        `engine` selects what performs the RELAX-NG check: "jing", or the
        experimental "salve" (the validator behind the pretext-tools VS Code
        extension, run through a jing-compatible shim). The engine is irrelevant
        to `method="server"`, which validates remotely.

        Returns the number of problems found at each severity, the number of
        experimental constructs surveyed, and the path of the report; or `None` if
        validation could not be performed at all.
        """
        if dest_dir is None:
            dest_dir = self._project.logs_abspath()
        dest_dir.mkdir(parents=True, exist_ok=True)

        overrides = None
        if engine == "salve":
            salve_command = utils.salve_shim_command()
            if salve_command is None:
                return None
            # Core reaches its RELAX-NG engine through the `jing` executable, so
            # standing in for jing is all it takes to swap the engine.
            overrides = {"jing": " ".join(salve_command)}
            self._project.init_core(overrides)
        try:
            report_name = core.validate(
                xml_source=self.source_abspath(),
                pub_file=self.publication_abspath().as_posix(),
                stringparams=self.stringparams.copy(),
                out_file=None,
                dest_dir=dest_dir.as_posix(),
                method=method,
                report_form=report_form,
            )
        except OSError as e:
            # Raised when the configured `jing` can't be found; core has already
            # logged which command it looked for.
            log.debug(f"Validation could not run: {e}")
            return None
        finally:
            if overrides is not None:
                # Put the project's own executables back for anything that follows.
                self._project.init_core()
        if report_name is None:
            # Core wrote no report for this run; do not read an earlier one.
            return None
        report = Path(report_name)
        if not report.exists():
            return None
        lines = report.read_text(encoding="utf-8").splitlines()
        # Every message names the check that raised it. The survey of
        # experimental constructs shares the report with the problems, under
        # the check "experimental", and is counted apart: using an experimental
        # construct is not a validation failure.
        return validation.count_messages(lines, report_form, report)

    def build(
        self,
        clean: bool = False,
        generate: bool = True,
        xmlid: t.Optional[str] = None,
        no_knowls: bool = False,
        latex: bool = False,
        clean_tmp_dirs: bool = True,
        latest_runestone: bool = False,
    ) -> None:
        """
        Builds the current target.  Options:
           - clean: boolean.  When True, empties the output directory first.
           - generate: boolean.  When True (default), generates any assets whose source has changed.
           - xmlid: optional string to specify the root of the subtree of the xml document to build.
           - no_knowls: boolean.  When True, uses hyperlinks in place of knowls.
           - latex: boolean.  When True, a PDF build also outputs its LaTeX source.
           - clean_tmp_dirs: boolean.  When False, keeps core's temporary directories.
           - latest_runestone: boolean.  When True, an HTML or slideshow build downloads the latest release of Runestone Services, in place of using the release bundled with the CLI (default).
        """
        # Divisions are built one at a time, by targets made for the purpose.
        if self.divisions is not None:
            self._build_divisions(
                clean=clean,
                generate=generate,
                xmlid=xmlid,
                no_knowls=no_knowls,
                latex=latex,
                clean_tmp_dirs=clean_tmp_dirs,
                latest_runestone=latest_runestone,
            )
            return

        # Add cli.version to stringparams.  Use only the major and minor version numbers.
        self.stringparams["cli.version"] = VERSION[: VERSION.rfind(".")]

        # Check for xml syntax errors and quit if xml invalid:
        try:
            # Access the source_element to trigger assembly if it hasn't been done yet.
            self.source_element()
        except Exception as e:
            log.error(f"Error assembling source file: {e}")
            raise RuntimeError("XML syntax for source file is invalid")
        if not utils.xml_syntax_is_valid(self.publication_abspath(), "publication"):
            raise RuntimeError("XML syntax for publication file is invalid")
        # Validate xml against schema; continue with warning if invalid:
        self.check_schema()

        # Clean output upon request
        if clean:
            self.clean_output()

        # Ensure the asset directories exist.
        self.ensure_asset_directories()

        # verify that a webwork_representations.xml file exists if it is needed; generated if needed.
        self.ensure_webwork_reps(clean_tmp_dirs=clean_tmp_dirs)

        # Generate needed assets unless requested not to.
        if generate:
            self.generate_assets(xmlid=xmlid, clean_tmp_dirs=clean_tmp_dirs)

        # Ensure the output directories exist.
        self.ensure_output_directory()

        # Modify stringparams for no_knowls
        if no_knowls:
            self.stringparams["debug.skip-knowls"] = "yes"

        # Proceed with the build
        with tempfile.TemporaryDirectory(prefix="ptxcli_") as tmp_xsl_str:
            # Put the custom xsl in a "cli_xsl" directory inside the temporary directory, so we can create a symlink to core from the temporary directory itself.
            tmp_xsl_path = Path(tmp_xsl_str) / "cli_xsl"
            # if custom xsl, copy it into a temporary directory (different from the building temporary directory)
            if (txp := self.xsl_abspath()) is not None:
                log.info(f"Building with custom xsl {txp}")
                utils.copy_custom_xsl(txp, tmp_xsl_path)
                custom_xsl = tmp_xsl_path / txp.name
            else:
                custom_xsl = None
            # A single division is cut out of the assembled source by a
            # stylesheet of ours, which wraps any custom one.
            if self._division is not None:
                custom_xsl = utils.copy_division_xsl(
                    tmp_xsl_path,
                    "html" if self.format == Format.HTML else "latex",
                    custom_xsl,
                    restart_numbering=self._restart_numbering(),
                )

            # warn if "publisher" is one of the string-param keys:
            if "publisher" in self.stringparams:
                log.warning(
                    "You specified a publication file via a stringparam. "
                    + "This is ignored in favor of the publication file given by the "
                    + "`publication` element in the project manifest."
                )

            log.info(f"Preparing to build into {self.output_dir_abspath()}.")
            # The core expects `out_file` to be the full path, not just a file name, if it's not None.
            output_filename = self._output_filename()
            out_file = (
                (self.output_dir_abspath() / output_filename).as_posix()
                if output_filename is not None
                else None
            )
            # The copy allows us to modify string params without affecting the original,
            # and avoids issues with core modifying string params
            stringparams_copy = self.stringparams.copy()
            if self._division is not None:
                stringparams_copy["cli.division"] = self._division
            if self.format == Format.HTML:
                if self.platform == Platform.RUNESTONE:
                    # The validator guarantees this.
                    assert self.compression is None
                    assert self.output_filename is None
                    # This is equivalent to setting `<platform host="runestone">` in the publication file.
                    stringparams_copy.update({"host-platform": "runestone"})
                    if (
                        core.get_platform_host(self.publication_abspath().as_posix())
                        != "runestone"
                    ):
                        log.warning(
                            "The platform host in the publication file is not set to runestone. Since the requested target has @platform='runestone', we will override the publication file's platform host."
                        )
                utils.ensure_css_node_modules()
                if self._division is not None and self.compression is not None:
                    # out_file is never None here: see `_output_filename`
                    assert out_file is not None and custom_xsl is not None
                    self._build_division_package(
                        stringparams_copy,
                        custom_xsl,
                        Path(out_file),
                        latest_runestone=latest_runestone,
                    )
                else:
                    core.html(
                        xml=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        file_format=self.compression or "html",
                        extra_xsl=custom_xsl,
                        out_file=out_file,
                        dest_dir=self.output_dir_abspath().as_posix(),
                        ext_rs_methods=partial(
                            utils.rs_methods, use_latest=latest_runestone
                        ),
                    )
            elif self.format == Format.PDF:
                if self.method == Method.FO:
                    # The LaTeX-free route: XSL-FO rendered by Apache FOP.
                    # Still experimental in core.
                    if custom_xsl is not None:
                        log.warning(
                            "Custom XSL is not supported by the XSL-FO route to a PDF, "
                            f'so the "xsl" setting of target "{self.name}" will be ignored.'
                        )
                    # The FO conversion renders every math element to SVG, and
                    # again to speech for the PDF/UA alternate text, both by
                    # shelling out to the MathJax/SRE node program.
                    utils.mjsre_npm_install()
                    core.pdf_fo(
                        xml=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        out_file=out_file,
                        dest_dir=self.output_dir_abspath().as_posix(),
                    )
                else:
                    # Otherwise we use the standard latex methods.
                    # Include latex source files if requested.
                    if self.latex_source:
                        latex = True
                    core.pdf(
                        xml=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        extra_xsl=custom_xsl,
                        out_file=out_file,
                        dest_dir=self.output_dir_abspath().as_posix(),
                        method=self._document_engine,
                        outputs="all" if latex else "pdf-only",
                        latex_format="latex",
                    )
                    if latex:
                        self._rename_build_directory_output(".pdf")
            elif self.format == Format.LATEX:
                core.pdf(
                    xml=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    extra_xsl=custom_xsl,
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    method=self._document_engine,
                    outputs="prebuild",
                    latex_format="latex",
                )
                self._rename_build_directory_output(".tex")
            elif self.format == Format.EPUB:
                utils.mjsre_npm_install()
                core.epub(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    file_format="epub",
                    math_format="svg",
                    stringparams=stringparams_copy,
                )
            elif self.format == Format.EPUB_NOZIP:
                utils.mjsre_npm_install()
                core.epub(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    file_format="nozip",
                    math_format="svg",
                    stringparams=stringparams_copy,
                )
            elif self.format == Format.KINDLE:
                utils.mjsre_npm_install()
                core.epub(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    file_format="epub",
                    math_format="kindle",
                    stringparams=stringparams_copy,
                )
            elif self.format == Format.REVEALJS:
                core.revealjs(
                    xml=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    file_format=None,
                    extra_xsl=custom_xsl,
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    ext_rs_methods=partial(
                        utils.rs_methods, use_latest=latest_runestone
                    ),
                )
            elif self.format == Format.BEAMER:
                if self.latex_source:
                    latex = True
                core.pdf(
                    xml=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    extra_xsl=custom_xsl,
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    method=self._document_engine,
                    outputs="all" if latex else "pdf-only",
                    latex_format="beamer",
                )
                if latex:
                    self._rename_build_directory_output(".pdf")
            elif self.format == Format.BRAILLE:
                log.warning(
                    "Braille output is still experimental, and requires additional libraries from liblouis (specifically the file2brl software)."
                )
                utils.mjsre_npm_install()
                core.braille(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    out_file=out_file,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    page_format=self.braille_mode,
                    stringparams=stringparams_copy,
                )
            elif self.format == Format.WEBWORK:
                core.webwork_sets(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    dest_dir=self.output_dir_abspath().as_posix(),
                    tgz=self.compression,
                    need_macros=True,
                )
            elif self.format == Format.CUSTOM:
                # Need to add the publication file to string params since xsltproc function doesn't include pubfile.
                stringparams_copy["publisher"] = self.publication_abspath().as_posix()
                core.xsltproc(
                    xsl=custom_xsl,
                    xml=self.source_abspath(),
                    result=out_file,
                    output_dir=self.output_dir_abspath().as_posix(),
                    stringparams=stringparams_copy,
                )
                utils.manage_directories(
                    self.output_dir_abspath(),
                    external_abs=self.external_dir_abspath(),
                    generated_abs=self.generated_dir_abspath(),
                )
            else:
                log.critical(f"Unknown format {self.format}")
                # Delete temporary directories left behind by core:
        try:
            core.release_temporary_directories(any_log_level=clean_tmp_dirs)
        except Exception as e:
            log.error(
                "Unable to release temporary directories.  Please report this error to pretext-support"
            )
            log.debug(e, exc_info=True)

    def _output_filename(self) -> t.Optional[str]:
        """
        The name for this target's single output file: a name made from the division's `xml:id` when the target builds one division (see `_division_output_name`), else `output_filename` when the manifest gives one, else `None`, which leaves the naming to core.
        """
        if self._division is not None:
            if self.format == Format.HTML and self.compression is None:
                # uncompressed HTML is a directory of files, not one file
                return None
            return self._division_output_name(self._division)
        return self.output_filename

    def _restart_numbering(self) -> bool:
        """
        Whether a division this target builds is numbered afresh, as if it were the whole document, in place of keeping the numbers it has there.  That is what `division_numbering` says, and when it says nothing, it is so for HTML only.
        """
        if self.division_numbering is None:
            return self.format == Format.HTML
        return self.division_numbering == DivisionNumbering.RESTART

    def _division_output_name(self, xmlid: str) -> str:
        """
        The name of what a target with `divisions` makes for the division `xmlid`: a file named for it, or a directory with its name when the output is HTML that is not compressed.
        """
        if self.format == Format.HTML:
            return xmlid if self.compression is None else xmlid + ".zip"
        return xmlid + (".tex" if self.format == Format.LATEX else ".pdf")

    def _build_division_package(
        self,
        stringparams: t.Dict[str, str],
        division_xsl: Path,
        zip_path: Path,
        latest_runestone: bool,
    ) -> None:
        """
        Build the HTML for this target's single division and zip it as `zip_path`.

        Core can zip an HTML build itself, but here the CLI does it, to give a SCORM package an identifier of its own and to leave out files that only add size (see `utils.package_division_html`).  Core's only other step for a SCORM package is a string parameter, set here instead.
        """
        assert self._division is not None
        scorm = self.compression == Compression.SCORM
        if scorm:
            stringparams["html.scorm"] = "yes"
        with tempfile.TemporaryDirectory(prefix="ptxcli_division_") as build_dir:
            core.html(
                xml=self.source_abspath(),
                pub_file=self.publication_abspath().as_posix(),
                stringparams=stringparams,
                xmlid_root=None,
                file_format="html",
                extra_xsl=division_xsl,
                out_file=None,
                dest_dir=build_dir,
                ext_rs_methods=partial(utils.rs_methods, use_latest=latest_runestone),
            )
            utils.package_division_html(
                Path(build_dir),
                zip_path,
                identifier=(
                    utils.scorm_identifier(self._document_name(), self._division)
                    if scorm
                    else None
                ),
            )
        log.info(f"Package for division {self._division} deposited as {zip_path}")

    def _document_name(self) -> str:
        """
        A name for this target's source document that stays the same from build to build: its `docinfo/document-id`, else the `xml:id` of its root division, else a slugged version of the document title, else the source file's name.
        """
        root = self.source_element()
        document_id = root.findtext("docinfo/document-id")
        if document_id is not None and document_id.strip() != "":
            return document_id.strip()
        for child in root:
            if child.tag != "docinfo":
                root_id = child.get(XML_ID)
                if root_id is not None:
                    return root_id
                # slugged document title: the title belongs to the root
                # division (the `book`), not to the `pretext` element, and may
                # hold markup, so all of its text is gathered
                title = child.find("title")
                if title is not None:
                    slug = utils.slugify(utils.plain_text(title))
                    if slug != "":
                        return slug
        return self.source_abspath().stem

    def _find_division(self, xmlid: str) -> ET._Element:
        """
        The one element of the assembled source with `xmlid` as its `xml:id`.  Raises a `ValueError` if there is not exactly one, or if it cannot be built as a document of its own.
        """
        found = t.cast(
            t.List[ET._Element],
            self.source_element().xpath("//*[@xml:id = $xmlid]", xmlid=xmlid),
        )
        if len(found) == 0:
            kinds = ", ".join(sorted(utils.STANDALONE_DIVISIONS))
            raise ValueError(
                f'Target "{self.name}" is to build the division "{xmlid}", but no element of the source has that xml:id.  (To select every division of one kind, name the kind: {kinds}.)'
            )
        if len(found) > 1:
            raise ValueError(
                f'Target "{self.name}" is to build the division "{xmlid}", but {len(found)} elements of the source have that xml:id.'
            )
        if not utils.division_can_stand_alone(found[0]):
            raise ValueError(
                f'Target "{self.name}" is to build "{xmlid}", but that is a "{found[0].tag}", which cannot be built as a document of its own.'
            )
        return found[0]

    def _warn_if_division_draft(self) -> None:
        """
        Warn, once, when this target builds divisions as PDF or LaTeX.  That route is an unfinished draft, on hold while the HTML and SCORM route is made solid: numbers can be wrong (a division of an appendix or a part, footnotes), and only the last division's LaTeX source is kept.
        """
        if self.format == Format.HTML or self._division_draft_warned:
            return
        self._division_draft_warned = True
        log.warning(
            f'Target "{self.name}" builds divisions of its source as {self.format.value.upper()}, '
            "which is an unfinished, experimental draft: expect wrong numbers in places, and "
            "changes without notice.  Building divisions as HTML or SCORM is the supported use."
        )

    def selected_divisions(self) -> t.List[str]:
        """
        The `xml:id` of each division that `divisions` selects, in document order and without repeats.

        Raises a `ValueError` if any word of `divisions` selects nothing.  A division of a named kind that has no `xml:id` cannot be selected, since there would be nothing to build it by or to name its output; each one is reported in a warning and left out.
        """
        assert self.divisions is not None
        if "," in self.divisions:
            raise ValueError(
                f'Target "{self.name}" has "divisions" with a comma in it.  Separate the words with spaces only.'
            )
        ids: t.Set[str] = set()
        kinds: t.Set[str] = set()
        for word in self.divisions.split():
            if word.startswith("#"):
                ids.add(word[1:])
            elif word in utils.STANDALONE_DIVISIONS:
                kinds.add(word)
            else:
                ids.add(word)
        # each single division must exist and be suitable
        for xmlid in sorted(ids):
            self._find_division(xmlid)
        selected: t.List[str] = []
        kinds_found: t.Set[str] = set()
        for element in self.source_element().iter():
            # comments and processing instructions have no string tag
            if not isinstance(element.tag, str):
                continue
            element_id = element.get(XML_ID)
            if element_id in ids:
                selected.append(element_id)
            elif element.tag in kinds:
                if element_id is None:
                    log.warning(
                        f'Target "{self.name}" skips a "{element.tag}" titled "{element.findtext("title")}", since it has no xml:id to build it by.'
                    )
                else:
                    kinds_found.add(element.tag)
                    selected.append(element_id)
        if kinds - kinds_found:
            missing = ", ".join(f'"{kind}"' for kind in sorted(kinds - kinds_found))
            raise ValueError(
                f'Target "{self.name}" has "divisions" naming the kind {missing}, but the source has no such division with an xml:id.'
            )
        if len(selected) == 0:
            raise ValueError(f'Target "{self.name}" has "divisions" that names none.')
        # drop repeats, keeping first appearances
        return list(dict.fromkeys(selected))

    def _piece_target(self, xmlid: str) -> "Target":
        """
        A copy of this target that builds the single division `xmlid`.  It shares this target's project, and its parsed source, so nothing is assembled or validated again.  HTML that is not compressed is a directory of files, so each division then gets a directory of its own.
        """
        update: t.Dict[str, t.Any] = {"divisions": None, "output_filename": None}
        if self.format == Format.HTML and self.compression is None:
            assert self.output_dir is not None
            update["output_dir"] = self.output_dir / self._division_output_name(xmlid)
        piece = self.model_copy(update=update)
        piece._division = xmlid
        return piece

    def _division_title(self, xmlid: str) -> str:
        """
        The title of the division `xmlid` as plain text, or its `xml:id` if it has none.
        """
        title = self._find_division(xmlid).find("title")
        text = "" if title is None else utils.plain_text(title)
        return text if text != "" else xmlid

    def _build_divisions(
        self,
        clean: bool,
        generate: bool,
        xmlid: t.Optional[str],
        no_knowls: bool,
        latex: bool,
        clean_tmp_dirs: bool,
        latest_runestone: bool,
    ) -> None:
        """
        Build each division that this target's `divisions` selects, as a document of its own, and gather the results into one zip file if the target has an `output_filename`.

        The work common to every division is done once, here: the source is parsed and checked, the output is cleaned, and assets are generated, for the whole document since that is one pass in place of one per division.
        """
        try:
            self.source_element()
        except Exception as e:
            log.error(f"Error assembling source file: {e}")
            raise RuntimeError("XML syntax for source file is invalid")
        self.check_schema()
        if xmlid is not None:
            log.warning(
                f'Target "{self.name}" always builds every division that its "divisions" selects, so the request to build only "{xmlid}" is ignored.'
            )
        self._warn_if_division_draft()
        divisions = self.selected_divisions()
        if self.output_filename is not None and any(
            self.output_filename == self._division_output_name(xmlid)
            for xmlid in divisions
        ):
            raise ValueError(
                f'Target "{self.name}" would write both a division and the zip of all its divisions to "{self.output_filename}".  Change "output-filename".'
            )
        if clean:
            self.clean_output()
        self.ensure_asset_directories()
        self.ensure_webwork_reps(clean_tmp_dirs=clean_tmp_dirs)
        if generate:
            self.generate_assets(clean_tmp_dirs=clean_tmp_dirs)
        self.ensure_output_directory()
        # A zip left by an earlier build would pass for this build's, were a
        # division to fail below before the new zip is made.
        if self.output_filename is not None:
            (self.output_dir_abspath() / self.output_filename).unlink(missing_ok=True)

        built: t.List[Path] = []
        for count, xmlid in enumerate(divisions, start=1):
            log.info(
                f'Building division "{xmlid}" ({count} of {len(divisions)}) for target {self.name}'
            )
            self._piece_target(xmlid).build(
                generate=False,
                no_knowls=no_knowls,
                latex=latex,
                clean_tmp_dirs=clean_tmp_dirs,
                latest_runestone=latest_runestone,
            )
            built.append(self.output_dir_abspath() / self._division_output_name(xmlid))
        if self.format == Format.HTML and self.compression is None:
            # Each division is a directory, so the target's own directory gets
            # a page that leads to them: `pretext view` opens it.
            utils.write_divisions_index(
                self.output_dir_abspath() / "index.html",
                heading=self._index_heading(),
                entries=[
                    (self._division_title(xmlid), f"{xmlid}/index.html")
                    for xmlid in divisions
                ],
            )
        if self.output_filename is not None:
            bundle = self.output_dir_abspath() / self.output_filename
            utils.bundle_divisions(built, bundle)
            log.info(f"All {len(built)} divisions gathered into {bundle}")

    def _index_heading(self) -> str:
        """
        A heading for the page that lists this target's divisions: the title of the whole document, or failing that the target's name.
        """
        for child in self.source_element():
            if child.tag != "docinfo":
                title = child.find("title")
                if title is not None:
                    text = utils.plain_text(title)
                    if text != "":
                        return text
        return self.name

    def _rename_build_directory_output(self, suffix: str) -> None:
        """
        Core's `pdf` honors `out_file` only when it copies the PDF alone.  When it copies its whole build directory instead (`outputs` of `all` or `prebuild`), the main file keeps the source's name, so rename that file (the `.tex` for a latex target, otherwise the `.pdf`) to `output_filename`.
        """
        output_filename = self._output_filename()
        if output_filename is None:
            return
        built = self.output_dir_abspath() / (self.source_abspath().stem + suffix)
        renamed = self.output_dir_abspath() / output_filename
        if built == renamed:
            return
        log.debug(f"Renaming {built} to {renamed}")
        renamed.parent.mkdir(parents=True, exist_ok=True)
        built.replace(renamed)

    def generate_assets(
        self,
        requested_asset_types: t.Optional[t.List[str]] = None,
        all_formats: bool = False,
        only_changed: bool = True,
        xmlid: t.Optional[str] = None,
        clean: bool = False,
        skip_cache: bool = False,
        slow: bool = False,
        clean_tmp_dirs: bool = True,
    ) -> None:
        """
        Generates assets for the current target.  Options:
           - requested_asset_types: optional list of which assets to generate (latex-image, sagemath, asymptote, etc).  Default will generate all asset types found in target.
           - all_formats: boolean to decide whether the output format of the assets will be just those that the target format uses (default/False) or all possible output formats for that asset (True).
           - only_changed: boolean.  When True (default), function will only generate asset types that have changed since last generation.  When False, all assets will be built (hash table will be ignored), althoug cached assets will still be used whenever possible.
           - xmlid: optional string to specify the root of the subtree of the xml document to generate assets within.
        """
        log.info("Generating any needed assets.")

        # Warn about schema errors here too, since assets are often generated
        # without a build.  A no-op when a build already ran the check.
        self.check_schema()

        # Whether references were asked for by name, which changes how a
        # project that has not opted into CSL styles is answered below.
        references_requested = (
            requested_asset_types is not None
            and "references" in requested_asset_types
            and "ALL" not in requested_asset_types
        )

        # To help with debugging, we are temporarily adding a stack generation step here.  The only way this will be called is if `pretext generate stack` is called explicitly.
        if requested_asset_types == ("stack",):
            try:
                core.stack_extraction(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=self.stringparams.copy(),
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "stack",
                )
            except Exception as e:
                log.error(f"Unable to generate some stack assets:\n {e}")
                log.debug(e, exc_info=True)
            finally:
                return

        # The command line hands over a tuple; the comparisons below are
        # with lists.
        if requested_asset_types is not None:
            requested_asset_types = list(requested_asset_types)

        # clear out the generated assets and cache if requested
        if clean:
            self.clean_assets()

        # Ensure that the generated_cache directories exist:
        for subdir in ["latex-image", "asymptote", "sageplot", "prefigure", "webwork"]:
            if not (self.generated_cache_abspath() / subdir).exists():
                (self.generated_cache_abspath() / subdir).mkdir(
                    parents=True, exist_ok=True
                )
        log.debug(
            f"Using cached assets in {self.generated_cache_abspath()} where possible."
        )
        # Two "ensure" functions call generate to get just a single asset.  Every generation step other than webwork must have webwork generated, so unless we are "ensuring" webwork, we will need to call ensure webwork.  Note if this function was called with just webwork, then we would move down and actually build webwork.
        if requested_asset_types != ["webwork"]:
            log.debug("Ensuring webwork representations file is present.")
            self.ensure_webwork_reps()
            # We also need to ensure myopenmath for all assets except webwork.  However, if we are generating only myopenmath, we should not ensure myopenmath again.
            if requested_asset_types != ["myopenmath"]:
                log.debug("Ensuring MyOpenMath XML files are present.")
                self.ensure_myopenmath_xml()

        # Start by getting the assets that need to be generated for the particular target.  This will either be all of them, or just the asset type that was specifically requested.
        if requested_asset_types is None or "ALL" in requested_asset_types:
            requested_asset_types = list(constants.ASSET_TO_XPATH.keys())
        log.debug(f"Assets generation requested for: {requested_asset_types}.")
        assets_by_format, asset_formats = self.asset_tables()
        requested_asset_types = [
            asset for asset in requested_asset_types if asset in assets_by_format
        ]
        log.debug(
            f"Based on format {self.format}, assets to be generated are: {requested_asset_types}."
        )
        # Rendering references and citations with CSL is opt-in: without a
        # journal or a style named in the publication file there is nothing
        # to render them with, and core would rightly object.
        if "references" in requested_asset_types and not self.publication_uses_csl():
            if references_requested:
                log.warning(
                    "References are rendered with a Citation Style Language (CSL) style, "
                    "which this project has not asked for.  Name a style as "
                    "`citation-stylesheet-language/@style`, or a journal that has one as `journal/@name`, "
                    "in the publication file's `common` element.  No references will be generated."
                )
            requested_asset_types.remove("references")
        # We always build the asset hash table, even if only_changed=True: this tells us which assets need to be built, and how to update the saved asset hash table at the end of the method.
        # utils.clean_asset_table purges any asset types from the loaded table that are no longer in the target.
        source_asset_table = self.generate_asset_table()
        saved_asset_table = utils.clean_asset_table(
            self.load_asset_table(), source_asset_table
        )
        # log.debug(f"Starting asset table: {source_asset_table}")
        # Keep only asset types that were requested:
        source_asset_table = {
            asset: source_asset_table[asset]
            for asset in source_asset_table
            if asset in requested_asset_types
        }
        # Throw away requested assets if they are not in source:
        requested_asset_types = [asset for asset in source_asset_table]
        log.debug(
            f"Based on what is in your source, the assets that will be considered are {requested_asset_types}."
        )

        # Change as of 2025-01-21: we no longer look for individual assets to generate, so the following logic is much simpler than previously.
        # We just need to decide whether to generate an asset type based on whether the saved asset table has a hash matching that in the source asset table.
        assets_to_generate = []
        if only_changed:
            for asset in requested_asset_types:
                if (
                    asset not in saved_asset_table
                    or saved_asset_table[asset] != source_asset_table[asset]
                ):
                    assets_to_generate.append(asset)
        else:
            assets_to_generate = requested_asset_types
        log.debug(f"Assets to be generated: {assets_to_generate}")

        # Now we have the correct list of assets we want to build.
        # We proceed to generate the assets that were requested.
        for asset in assets_to_generate:
            self.ensure_asset_directories(asset)

        # Check if all formats are requested and modify accordingly.
        if all_formats:
            for asset in assets_to_generate:
                asset_formats[asset] = ["all"]

        # We will keep track of the assets that were successful to update cache at the end.
        successful_assets: t.List[str] = []
        # The copy allows us to modify string params without affecting the original,
        # and avoids issues with core modifying string params
        stringparams_copy = self.stringparams.copy()
        # generate assets by calling appropriate core functions :
        if "webwork" in assets_to_generate:
            try:
                core.webwork_to_xml(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    abort_early=False,
                    dest_dir=(self.generated_dir_abspath() / "webwork").as_posix(),
                    server_params=None,
                    ext_converter=partial(
                        generate.individual_webwork,
                        cache_dir=self.generated_cache_abspath(),
                        skip_cache=skip_cache,
                    ),
                )
                successful_assets.append("webwork")
            except Exception as e:
                log.error(
                    "Unable to generate webwork.  If you already have WeBWorK representation files, this might result in unpredictable behavior."
                )
                log.warning(e)
                log.debug(e, exc_info=True)
        if "myopenmath" in assets_to_generate:
            try:
                core.mom_static_problems(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=(self.generated_dir_abspath() / "problems").as_posix(),
                )
                successful_assets.append("myopenmath")
            except Exception as e:
                log.error("Unable to generate MyOpenMath static files.")
                log.warning(e)
                log.debug(e, exc_info=True)
        # The dynamic-subs asset output is required for the subsequent asset generation, so needs to be near the top.
        if "dynamic-subs" in assets_to_generate:
            try:
                utils.ensure_dynsub_node_modules()
                core.dynamic_substitutions(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "dynamic_subs",
                    ext_rs_methods=utils.rs_methods,
                )
                successful_assets.append("dynamic-subs")
            except Exception as e:
                log.error(
                    f"Unable to extract some dynamic exercise substitutions: \n{e}"
                )
                log.debug(e, exc_info=True)
        if "qrcode" in assets_to_generate:
            log.warning("Now generating QR codes")
            try:
                # Warn if trying to generate qrcodes without a base URL.
                base_url = self._read_publication_file_subset().baseurl
                if base_url is None:
                    log.warning(
                        "You are trying to generate qrcodes, but the publication file does not have a base URL. "
                        + "This will result in qrcodes that do not point to anything meaningful."
                    )
                core.qrcode(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "qrcode",
                )
                successful_assets.append("qrcode")
            except Exception as e:
                log.error(f"Unable to generate some qrcodes:\n {e}")
                log.debug(e, exc_info=True)
        if "latex-image" in assets_to_generate:
            log.warning("Now generating latex images")
            try:
                for outformat in asset_formats["latex-image"]:
                    core.latex_image_conversion(
                        xml_source=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        dest_dir=self.generated_dir_abspath() / "latex-image",
                        outformat=outformat,
                        method=self.latex_engine,
                        ext_converter=partial(
                            generate.individual_latex_image,
                            cache_dir=self.generated_cache_abspath(),
                            skip_cache=skip_cache,
                        ),
                        # Note: partial(...) is from functools and allows us to pass the extra arguments cache_dir and skip_cache and still pass the resulting function object to core's conversion function.
                    )
                successful_assets.append("latex-image")
            except Exception as e:
                log.error(f"Unable to generate some latex-image assets:\n {e}")
                log.debug(e, exc_info=True)
        if "asymptote" in assets_to_generate:
            try:
                for outformat in asset_formats["asymptote"]:
                    core.asymptote_conversion(
                        xml_source=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        dest_dir=self.generated_dir_abspath() / "asymptote",
                        outformat=outformat,
                        method=self.asy_method,
                        ext_converter=partial(
                            generate.individual_asymptote,
                            cache_dir=self.generated_cache_abspath(),
                            skip_cache=skip_cache,
                        ),
                    )
                successful_assets.append("asymptote")
            except Exception as e:
                log.error(f"Unable to generate some asymptote elements: \n{e}")
                log.debug(e, exc_info=True)
        if "sageplot" in assets_to_generate:
            try:
                for outformat in asset_formats["sageplot"]:
                    core.sage_conversion(
                        xml_source=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        dest_dir=self.generated_dir_abspath() / "sageplot",
                        outformat=outformat,
                        ext_converter=partial(
                            generate.individual_sage,
                            cache_dir=self.generated_cache_abspath(),
                            skip_cache=skip_cache,
                        ),
                    )
                successful_assets.append("sageplot")
            except Exception as e:
                log.error(f"Unable to generate some sageplot images:\n {e}")
                log.debug(e, exc_info=True)
        if "prefigure" in assets_to_generate:
            try:
                for outformat in asset_formats["prefigure"]:
                    core.prefigure_conversion(
                        xml_source=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        dest_dir=self.generated_dir_abspath() / "prefigure",
                        outformat=outformat,
                        ext_converter=partial(
                            generate.individual_prefigure,
                            cache_dir=self.generated_cache_abspath(),
                            skip_cache=skip_cache,
                        ),
                    )
                successful_assets.append("prefigure")
            except Exception as e:
                log.error(f"Unable to generate some prefigure images:\n {e}")
                log.debug(e, exc_info=True)
        if "interactive" in assets_to_generate:
            try:
                # Ensure playwright is installed:
                utils.playwright_install()
                core.preview_images(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "preview",
                    method="slow" if slow else "fast",
                )
                successful_assets.append("interactive")
            except Exception as e:
                log.error(f"Unable to generate some interactive previews: \n{e}")
                log.debug(e, exc_info=True)
        if "youtube" in assets_to_generate:
            try:
                core.youtube_thumbnail(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "youtube",
                )
                successful_assets.append("youtube")
            except Exception as e:
                log.error(f"Unable to generate some youtube thumbnails: \n{e}")
                log.debug(e, exc_info=True)
            # youtube also requires the play button.
            self.ensure_play_button()
        if "gdscript" in assets_to_generate:
            try:
                core.gdscript_pck(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "gdscript",
                )
                successful_assets.append("gdscript")
            except Exception as e:
                log.error(f"Unable to generate some GDScript pck archives:\n {e}")
                log.debug(e, exc_info=True)

        if "mermaid" in assets_to_generate:
            try:
                for outformat in asset_formats["mermaid"]:
                    core.mermaid_images(
                        xml_source=self.source_abspath(),
                        pub_file=self.publication_abspath().as_posix(),
                        stringparams=stringparams_copy,
                        xmlid_root=xmlid,
                        dest_dir=self.generated_dir_abspath() / "mermaid",
                        outformat=outformat,
                    )
                    successful_assets.append("mermaid")
            except Exception as e:
                log.error(f"Unable to generate some mermaid images: \n{e}")
                log.debug(e, exc_info=True)
        if "codelens" in assets_to_generate:
            try:
                core.tracer(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "trace",
                )
                successful_assets.append("codelens")
            except Exception as e:
                log.error(f"Unable to generate some codelens traces: \n{e}")
                log.debug(e, exc_info=True)
        if "datafile" in assets_to_generate:
            try:
                core.datafiles_to_xml(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "datafile",
                )
                successful_assets.append("datafile")
            except Exception as e:
                log.error(f"Unable to generate some datafiles:\n {e}")
                log.debug(e, exc_info=True)
        if "references" in assets_to_generate:
            try:
                core.references(
                    xml_source=self.source_abspath(),
                    pub_file=self.publication_abspath().as_posix(),
                    stringparams=stringparams_copy,
                    xmlid_root=xmlid,
                    dest_dir=self.generated_dir_abspath() / "references",
                )
                successful_assets.append("references")
            except Exception as e:
                log.error(f"Unable to generate some references:\n {e}")
                log.debug(e, exc_info=True)
        # Delete temporary directories left behind by core:
        try:
            core.release_temporary_directories(any_log_level=clean_tmp_dirs)
        except Exception as e:
            log.debug("Unable to release temporary directories.")
            log.debug(e, exc_info=True)
        # After all assets are generated, update the asset cache (but we shouldn't do this if we didn't generate any assets successfully)
        log.debug(f"Updated these assets successfully: {successful_assets}")
        unsuccessful_assets = [
            asset for asset in assets_to_generate if asset not in successful_assets
        ]
        log.debug(f"These assets were unsuccessful: {unsuccessful_assets}")
        if not xmlid:
            # If the build limited by xmlid, then we don't know that all assets of that type were build correctly, so we only do this if not generating a subset.
            # First create a list of unsuccessful assets to log:
            for asset_type in successful_assets:
                saved_asset_table[asset_type] = source_asset_table[asset_type]
            for asset_type in unsuccessful_assets:
                log.debug(
                    f"Asset type {asset_type} was requested to be generated, but was not generated successfully.  This asset type will be regenerated on the next build, even if the source files have not changed, since we can't be sure that the existing generated assets are up to date."
                )
                saved_asset_table.pop(asset_type, None)
            # Save the asset table to disk:
            self.save_asset_table(saved_asset_table)
        log.info("Finished generating assets.\n")


class Project(pxml.BaseXmlModel, tag="project", search_mode=SearchMode.UNORDERED):
    """
    Representation of a PreTeXt project: a Path for the project
    on the disk, and Paths for where to build output and maintain a site.

    To create a Project object from a project.ptx file, use the `Project.parse()` method.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    ptx_version: t.Literal["2"] = pxml.attr(name="ptx-version", default="2")
    _executables: Executables
    # A path, relative to the project directory (defined by `self.abspath()`), prepended to any target's `source`.
    source: Path = pxml.attr(default=Path("source"))
    # The absolute path of the project file (typically, `project.ptx`).
    _path: Path = PrivateAttr(default=Path("."))

    # Allow a relative path; if it's a directory, assume a `project.ptx` suffix. Make the path absolute.
    @classmethod
    def validate_path(cls, path: t.Union[Path, str]) -> Path:
        path = Path(path).resolve()
        # Note: we don't require the `project.ptx` file to exist, since this can be created from API calls instead of being read in from a project file.
        return path / "project.ptx" if path.is_dir() else path

    # A path, relative to the project directory, prepended to any target's `publication`.
    publication: Path = pxml.attr(default=Path("publication"))
    # A path, relative to the project directory, prepended to any target's `output_dir`.
    output_dir: Path = pxml.attr(name="output-dir", default=Path("output"))
    # A path to the directory holding a project's landing page(s).
    site: Path = pxml.attr(default=Path("site"))
    # A path to stage files for deployment
    stage: Path = pxml.attr(default=Path("output/stage"))
    # A path, relative to the project directory, prepended to any target's `xsl`.
    xsl: Path = pxml.attr(default=Path("xsl"))
    # A path, relative to the project directory, for storing cached generated assets
    generated_cache: Path = pxml.attr(default=Path(".cache"))
    targets: t.List[Target] = pxml.wrapped(
        "targets", pxml.element(tag="target", default=[])
    )

    # The method for generating asymptote images can be specified at the project level, and overridden at the target level.
    #
    # TODO: why is this optional, if there's a non-optional default? How would it ever be optional if loaded from an XML file?
    asy_method: t.Optional[AsyMethod] = pxml.attr(
        name="asy-method", default=AsyMethod.LOCAL
    )

    # See the docs on `Target.server`; they apply here as well.
    server: t.List[Server] = pxml.element(default=[])

    @field_validator("server")
    @classmethod
    def server_validator(cls, v: t.List[Server]) -> t.List[Server]:
        # Ensure the names are unique.
        if len(set([server.name for server in v])) != len(v):
            raise ValueError("Server names must not be repeated.")
        return v

    # cname attribute on project for writing into a `CNAME` file as part of a deploy.
    cname: t.Optional[str] = pxml.attr(default=None)

    # This validator sets the `_path`, which is provided in the validation context. It can't be loaded from the XML, since this is metadata about the XML (the location of the file it was loaded from).
    # (It's unclear why the typing of the next line is causing issues.)
    @model_validator(mode="after")
    def set_metadata(self, info: ValidationInfo) -> "Project":
        c = info.context
        p = c and c.get("_path")
        # Only assign the path if a valid path was provided in the context.
        if p:
            self._path = p

        # Load the executables, if possible.
        try:
            e_bytes = (self._path.parent / "executables.ptx").read_bytes()
        except FileNotFoundError:
            # If this isn't found, use the already-set default value.
            self._executables = Executables()
        else:
            self._executables = Executables.from_xml(e_bytes)

        return self

    def __init__(self, **kwargs: t.Any):
        # Don't set them now, since Pydantic will reject this (extra attributes are forbidden in this model).
        deferred = {}
        for key in ("_path", "_executables"):
            if key in kwargs:
                deferred[key] = kwargs.pop(key)

        # Build the model without these "extra" attributes.
        super().__init__(**kwargs)

        # Instead, set them after the model was constructed.
        for key, value in deferred.items():
            setattr(self, key, value)
        self._path = self.validate_path(self._path)

        # Always initialize core when a project is created:
        self.init_core()

    @classmethod
    def parse(
        cls,
        path: t.Union[Path, str] = Path("."),
        global_manifest: bool = False,
    ) -> "Project":
        _path = cls.validate_path(path)
        # TODO: nicer errors if these files aren't found.
        xml_bytes = _path.read_bytes()

        # Now that we have read the project manifest into xml_bytes, we can go back to the current working directory in case we are using the global manifest. Note that while validate_path returns a path ending in project.ptx, everything past this ignores that suffix, but does take the parent, so we need to include it.
        if global_manifest:
            _path = cls.validate_path(Path("."))

        # Determine the version of this project file.
        class ProjectVersionOnly(pxml.BaseXmlModel, tag="project"):
            ptx_version: t.Optional[str] = pxml.attr(name="ptx-version", default=None)

        p_version_only = ProjectVersionOnly.from_xml(xml_bytes)
        if p_version_only.ptx_version is not None:
            p = Project.from_xml(xml_bytes, context={"_path": _path})
        else:
            legacy_project = LegacyProject.from_xml(_path.read_bytes())
            # Legacy projects didn't specify a base output directory, so we need to move up one level.
            # Translate from old target format to new target format.
            new_targets: t.List[Target] = []
            for tgt in legacy_project.targets:
                compression: t.Optional[Compression] = None
                braille_mode: t.Optional[BrailleMode] = None
                if tgt.format == "html-zip":
                    format = Format.HTML
                    compression = Compression.ZIP
                elif tgt.format == "webwork-sets":
                    format = Format.WEBWORK
                elif tgt.format == "webwork-sets-zipped":
                    format = Format.WEBWORK
                    compression = Compression.ZIP
                elif tgt.format == "braille-electronic":
                    format = Format.BRAILLE
                    braille_mode = BrailleMode.ELECTRONIC
                elif tgt.format == "braille-emboss":
                    format = Format.BRAILLE
                    braille_mode = BrailleMode.EMBOSS
                else:
                    format = Format(tgt.format.value)
                d = tgt.model_dump()
                del d["format"]

                # Ensure publication file exists (necessary for v2 validation)
                if not Path(tgt.publication).exists():
                    log.warning(
                        f"Publication file at {tgt.publication} does not exist."
                    )
                    log.warning(f"{tgt.name} will not be available.")
                    continue

                # Remove the `None` from optional values, so the new format can replace these.
                for key in ("deploy_dir", "xsl", "latex_engine"):
                    if d[key] is None:
                        del d[key]

                # Include the braille mode only if it was specified.
                if braille_mode is not None:
                    d["braille_mode"] = braille_mode

                # Convert from old stringparams format to new format.
                d["stringparams"] = {
                    old_stringparam["key"]: old_stringparam["value"]
                    for old_stringparam in d["stringparams"]
                }
                # Build a Target from these transformations.
                new_target = Target(
                    format=format,
                    compression=compression,
                    **d,
                )
                new_targets.append(new_target)

            # Replace the old targets with the new targets.
            d = legacy_project.model_dump()
            d["targets"] = new_targets
            # Rename from `executables` to `_executables` when moving from the old to new project format.
            # The conversion matters: the legacy element names only a subset of the
            # executables core needs, so the rest (`mermaid`, `perl`, `fop`, `jing`)
            # must come from the modern model's defaults.
            d["_executables"] = Executables.from_legacy(legacy_project.executables)
            d.pop("executables")
            p = Project(
                ptx_version="2",
                _path=_path,
                # Since there was no `publication` path in the old format's `<project>` element, use an empty path. (A nice feature: if all target publication files begin with `publication`, avoid this.)
                publication=Path(""),
                # The same is true for these paths.
                source=Path(""),
                output_dir=Path(""),
                site=Path(""),
                xsl=Path(""),
                **d,
            )

        # Set the `_project` for each target, which isn't handled in the XML.
        for _tgt in p.targets:
            _tgt._project = p
            _tgt.post_validate()
        # if global_manifest:
        #    p._path = Path(".")
        return p

    def new_target(
        self, name: str, format: t.Union[str, Format], **kwargs: t.Any
    ) -> Target:
        t = Target(name=name, format=Format(format), **kwargs)
        # Set this after constructing the Target, since extra attributes are not allowed in this model.
        t._project = self
        t.post_validate()
        self.targets.append(t)
        return t

    def _get_target(
        self,
        # If `name` is `None`, return the default (first) target; otherwise, return the target given by `name`.
        name: t.Optional[str] = None,
        # Returns the target if found, or `None`` if it's not found.
    ) -> t.Optional["Target"]:
        if len(self.targets) == 0:
            # no target to return
            return None
        if name is None:
            # return default target
            return self.targets[0]
        try:
            # return first target matching the provided name
            return next(t for t in self.targets if t.name == name)
        except StopIteration:
            # if there is no target matching, check if there is a format
            # that matches. Use that as a backup with a warning
            for target in self.targets:
                if target.format == name:
                    true_name = target.name
                    log.warning(
                        f"Could not find a target '{name}', but found a target '{true_name}' with format='{name}'; using this target."
                    )
                    return target
            # but no such target was found
            return None

    # Return `True` if the target exists.
    def has_target(
        self,
        # See `name` from `_get_target`.
        name: t.Optional[str] = None,
    ) -> bool:
        return self._get_target(name) is not None

    def get_target(
        self,
        # See `name` from `_get_target`.
        name: t.Optional[str] = None,
        log_info_for_none: bool = True,
    ) -> "Target":
        t = self._get_target(name)
        assert t is not None
        if name is None and log_info_for_none:
            log.info(f'Since no target was supplied, we will use "{t.name}".\n')
        return t

    def target_names(self, *args: str) -> t.List[str]:
        # Optional arguments are formats: returns list of targets that have that format.
        names = []
        for target in self.targets:
            if not args or target.format in args:
                names.append(target.name)
        return names

    def abspath(self) -> Path:
        # Since `_path` stores the path to the project file, the parent of this gives the directory it resides in.
        return self._path.parent

    def source_abspath(self) -> Path:
        return self.abspath() / self.source

    def publication_abspath(self) -> Path:
        return self.abspath() / self.publication

    def generated_cache_abspath(self) -> Path:
        return self.abspath() / self.generated_cache

    def prune_cache(self, dry_run: bool = False) -> t.List[Path]:
        """
        Removes cached generated assets whose source no longer appears in any target of the project.  Returns the removed (or, with dry_run, removable) files.
        """
        # Targets can differ in source, publication file, and stringparams, each of which can change the extracted asset source (and so its hash).  Keep anything live for any target, extracting once per distinct combination.
        live_hashes: t.Dict[str, t.Set[str]] = {}
        seen = set()
        for target in self.targets:
            key = (
                target.source_abspath(),
                target.publication_abspath(),
                tuple(sorted(target.stringparams.items())),
            )
            if key in seen:
                continue
            seen.add(key)
            log.info(f"Extracting asset sources for target {target.name}.")
            target_hashes = generate.extracted_asset_hashes(
                target.source_abspath(),
                target.publication_abspath(),
                target.stringparams,
            )
            for asset_type, hashes in target_hashes.items():
                live_hashes.setdefault(asset_type, set()).update(hashes)
        return generate.prune_cache(
            self.generated_cache_abspath(), live_hashes, dry_run=dry_run
        )

    def output_dir_abspath(self) -> Path:
        return self.abspath() / self.output_dir

    def stage_abspath(self) -> Path:
        return self.abspath() / self.stage

    def site_abspath(self) -> Path:
        return self.abspath() / self.site

    def logs_abspath(self) -> Path:
        # Where the CLI already writes its own logs; `.gitignore`d in a project.
        return self.abspath() / "logs"

    def deploy_strategy(
        self,
    ) -> t.Literal["default_target", "pelican_default", "pelican_custom", "static"]:
        if len(self.deploy_targets()) == 0:
            return "default_target"
        if not self.site_abspath().exists():
            return "pelican_default"
        if (self.site_abspath() / "site.ptx").exists() or (
            self.site_abspath() / "site.json"
        ).exists():
            return "pelican_custom"
        return "static"

    def xsl_abspath(self) -> Path:
        return self.abspath() / self.xsl

    def server_process(
        self,
        access: t.Literal["public", "private"] = "private",
        port: int = 8128,
    ) -> multiprocessing.Process:
        """
        Returns a process for running a simple local web server
        providing the contents of the output directory.
        """
        # This seems to still work, but now that we don't have a --watch option, using multiprocessing probably isn't necessary.  Consider removing in the future.
        return multiprocessing.Process(
            target=utils.serve_forever,
            args=[self.abspath(), access, port],
        )

    def get_executables(self) -> Executables:
        return self._executables

    def init_core(
        self, executable_overrides: t.Optional[t.Dict[str, str]] = None
    ) -> None:
        # `executable_overrides` swaps in a different command for an executable
        # for the duration of one operation (calling `init_core()` again with no
        # overrides restores the project's own). Used to run validation through
        # an engine other than the configured `jing`.
        exec_dict = self._executables.model_dump()
        if executable_overrides is not None:
            exec_dict.update(executable_overrides)
        # core does not support None as an executable value, so we must
        # adjust accordingly
        for k in exec_dict:
            if exec_dict[k] is None:
                exec_dict[k] = "None"
        core.set_executables(exec_dict)

    def deploy_targets(self) -> t.List[Target]:
        return [tgt for tgt in self.targets if tgt.to_deploy()]

    def standalone_targets(self) -> t.List[Target]:
        return [tgt for tgt in self.targets if tgt.is_standalone()]

    def stage_deployment(self) -> None:
        # First empty the stage directory (as long as it is safely in the project directory).
        if (
            self.stage_abspath().exists()
            and self.abspath() in self.stage_abspath().parents
        ):
            shutil.rmtree(self.stage_abspath())
            log.debug("Removed old stage directory")

        # Ensure stage directory exists
        self.stage_abspath().mkdir(parents=True, exist_ok=True)

        strategy = self.deploy_strategy()

        log.info(f"Staging deployment according to strategy {strategy}")

        if strategy == "default_target":
            target = self.get_target()
            if target is None:
                log.error("Target not found.")
                return
            if not target.output_dir_abspath().exists():
                log.error(
                    f"No build for `{target.name}` was found in the directory `{target.output_dir_abspath()}`."
                )
                log.error(
                    f"Try running `pretext build {target.name}` to build your project first."
                )
                return
            log.info(
                f"Staging latest build located in `{target.output_dir_abspath()}` at `{self.stage_abspath()}`."
            )
            log.info("")
            shutil.copytree(
                target.output_dir_abspath(),
                self.stage_abspath(),
                dirs_exist_ok=True,
            )
        else:
            # Stage all deploy targets
            for target in self.deploy_targets():
                if not target.output_dir_abspath().exists():
                    log.warning(
                        f"No build for `{target.name}` was found in the directory `{target.output_dir_abspath()}`."
                        + f"Try running `pretext build {target.name}` to build this component first."
                    )
                    log.info("Skipping this target for now.")
                else:
                    shutil.copytree(
                        target.output_dir_abspath(),
                        target.deploy_dir_abspath(),
                        dirs_exist_ok=True,
                    )
                    log.info(
                        f"Staging `{target.name}` at `{target.deploy_dir_abspath()}`."
                    )
            # Stage the site. (This is done last to overwrite any files generated by targets.)
            if strategy == "static":
                log.info(
                    f"Staging custom static site located in `{self.site.resolve()}` at `{self.stage_abspath()}`."
                )
                shutil.copytree(
                    self.site.resolve(),
                    self.stage_abspath(),
                    dirs_exist_ok=True,
                )
            else:  # strategy == "pelican_default" or "pelican_custom"
                if PELICAN_NOT_INSTALLED:
                    log.error(
                        "Pelican is not installed. Please install Pelican to use this feature."
                    )
                    return
                if strategy == "pelican_custom":
                    log.warning(
                        "Support for customizing websites generated by PreTeXt-CLI is experimental!"
                    )
                    log.warning(
                        "Configurations are subject to change from version-to-version without notice."
                    )
                    log.warning(
                        "Discussion: https://github.com/PreTeXtBook/pretext-cli/discussions/766"
                    )
                with tempfile.TemporaryDirectory(prefix="ptxcli_") as tmp_dir_str:
                    log.info(f"Staging generated site at `{self.stage_abspath()}`.")
                    # set variables
                    config = utils.pelican_default_settings()
                    config["OUTPUT_PATH"] = str(self.stage_abspath())
                    if strategy == "pelican_custom":
                        config["PATH"] = str(self.site_abspath())
                    else:
                        config["PATH"] = tmp_dir_str
                    root = self.deploy_targets()[0].source_element()
                    for title_ele in root.iterdescendants("title"):
                        config["SITENAME"] = title_ele.text
                        break
                    else:
                        config["SITENAME"] = "My PreTeXt Project"
                    for subtitle_ele in root.iterdescendants("subtitle"):
                        config["SITESUBTITLE"] = subtitle_ele.text
                        break
                    for blurb_ele in root.iterdescendants("blurb"):
                        config["PTX_SITE_DESCRIPTION"] = blurb_ele.text
                        break
                    config["PTX_TARGETS"] = [
                        (t.name.capitalize(), t.deploy_path())
                        for t in self.deploy_targets()
                    ]
                    # The landing page links to every deployed target, so if
                    # any of them is unlisted, the landing page is too: it
                    # would otherwise lead crawlers straight to it.  Otherwise
                    # it is public if any target says so, and makes no choice
                    # if none does.  A custom site may still say otherwise
                    # with `ptx-visibility`.
                    visibility = {
                        tgt.name: tgt.publication_visibility()
                        for tgt in self.deploy_targets()
                    }
                    unlisted = [
                        name for name, vis in visibility.items() if vis == "unlisted"
                    ]
                    if unlisted:
                        config["PTX_VISIBILITY"] = "unlisted"
                        log.info(
                            "Marking the generated site as unlisted for search engines, as "
                            + f"the publication file of {', '.join(unlisted)} asks."
                        )
                    elif "public" in visibility.values():
                        config["PTX_VISIBILITY"] = "public"
                    else:
                        config["PTX_VISIBILITY"] = ""
                    if strategy == "pelican_custom":
                        if (self.site_abspath() / "site.ptx").exists():
                            customization = ET.parse(self.site_abspath() / "site.ptx")
                            customization.xinclude()
                            for child in customization.getroot():
                                config[str(child.tag).upper().replace("-", "_")] = (
                                    child.text
                                )
                        else:
                            with open(self.site_abspath() / "site.json") as f:
                                customization = json.load(f)
                            config = {**config, **customization}
                    pelican.Pelican(pelican.settings.configure_settings(config)).run()  # type: ignore
            log.info(f"Deployment is now staged at `{self.stage_abspath()}`.")

    def deploy(
        self,
        update_source: bool = True,
        stage_only: bool = False,
        skip_staging: bool = False,
        no_push: bool = False,
    ) -> None:
        if not skip_staging:
            self.stage_deployment()
        if not stage_only:
            utils.publish_to_ghpages(
                self.stage_abspath(), update_source, no_push=no_push, cname=self.cname
            )

    def is_git_managed(self) -> bool:
        return (self.abspath() / ".git").exists()

    def update_boilerplate(self, backup: bool = False, force: bool = False) -> None:
        """
        Checks each of the managed files in a project.  If the file matches the
        hash of the default file for the provided version, the file will be updated
        to the newest version.  If it does not match, this means the user modified it.
        In that case, we warn, add a note to the top of the file, and continue.

        The managed files are stored in constants.PROJECT_RESOURCES:
        - project.ptx
        - requirements.txt
        - .gitignore
        - .devcontainer.json
        - .github/workflows/pretext-cli.yml
        """

        for resource in constants.PROJECT_RESOURCES:
            if resource in constants.GIT_RESOURCES and not self.is_git_managed():
                # We don't want git specific files if not in a git repo, so move on.
                continue
            project_resource_path = (
                self.abspath() / constants.PROJECT_RESOURCES[resource]
            ).resolve()
            if force:
                self.add_boilerplate(resource, backup=True)
                log.info(f"Generated resource file {resource}.")
                continue
            if not project_resource_path.exists():
                self.add_boilerplate(resource)
                log.info(f"Generated resource file {resource}.")
                continue
            # Since file already existed, we read its content and check if it is unmodified
            if utils.is_unmodified(resource, project_resource_path.read_bytes()):
                log.info(
                    f"Resource {resource} has not changed since it was originially generated by PreTeXt, so it will be updated to the latest version."
                )
                self.add_boilerplate(resource, backup)
            else:
                log.warning(
                    f"Resource {resource} has been modified since created by PreTeXt and will not be updated.\n"
                )

        for depr_resource in constants.DEPRECATED_PROJECT_RESOURCES:
            project_resource_path = (
                self.abspath() / constants.DEPRECATED_PROJECT_RESOURCES[depr_resource]
            ).resolve()
            if project_resource_path.exists():
                # check if file is unmanaged by PreTeXt
                if utils.is_unmodified(
                    depr_resource,
                    project_resource_path.read_bytes(),
                ):
                    self.remove_boilerplate(depr_resource)
                log.warning(f"The deprecated {depr_resource} file has been deleted.")
        return

    def add_boilerplate(self, resource: str, backup: bool = False) -> None:
        """
        Adds the boilerplate file for the given resource to the project. Unless `backup` is set to `True`, the existing file will be overwritten without making a backup.
        """
        if resource not in constants.PROJECT_RESOURCES:
            raise TypeError(
                f"{resource} is not a resource distributed with PreTeXt-CLI."
            )
        project_resource_path = (
            self.abspath() / constants.PROJECT_RESOURCES[resource]
        ).resolve()
        if project_resource_path.exists() and backup:
            backup_resource_path = (
                project_resource_path.parent / f"{project_resource_path.name}.bak"
            )
            shutil.copyfile(project_resource_path, backup_resource_path)
            log.debug(
                f"Created a backup of the existing {resource} file at {backup_resource_path}."
            )
        # All resources except requirements.txt are copied from templates.  We assume this should be done.
        if resource != "requirements.txt":
            resource_path = resources.resource_base_path() / "templates" / resource
            project_resource_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(resource_path, project_resource_path)
            log.debug(f"Generated `{project_resource_path}`\n")
        else:
            # requirements.txt is generated with the latest version of PreTeXt
            requirements_txt = f"# This file was automatically generated with PreTeXt {VERSION}.\npretext == {VERSION}\n"
            project_resource_path.write_text(requirements_txt)
            log.debug(f"Generated `{project_resource_path}`\n")
        return

    def remove_boilerplate(self, resource: str, backup: bool = True) -> None:
        """
        Removes the boilerplate file for the given resource from the project.  By default, a backup file is created.
        """
        # Unlikely we would remove a resource in project_resources, but for future-proofing, we add this check.
        if resource in constants.PROJECT_RESOURCES:
            project_resource_path = (
                self.abspath() / constants.PROJECT_RESOURCES[resource]
            )
        elif resource in constants.DEPRECATED_PROJECT_RESOURCES:
            project_resource_path = (
                self.abspath() / constants.DEPRECATED_PROJECT_RESOURCES[resource]
            ).resolve()
        else:
            raise TypeError(
                f"{resource} is not a resource distributed with PreTeXt-CLI."
            )
        if backup:
            backup_resource_path = (
                project_resource_path.parent / f"{project_resource_path.name}.bak"
            )
            shutil.copyfile(project_resource_path, backup_resource_path)
            log.debug(
                f"Created a backup of the existing {resource} file at {backup_resource_path}."
            )
        project_resource_path.unlink()
        log.debug(f"Removed `{project_resource_path}`\n")
        return

    def generate_boilerplate(
        self,
        skip_unmanaged: bool = True,
        update_requirements: bool = False,
        resources: t.Optional[t.List[str]] = None,
        remove_deprecated: bool = True,
    ) -> None:
        """
        `generate_boilerplate` has been depricated.  Use update_boilerplate instead.
        """
        log.error(
            "the `generate_boilerplate` method has been deprecated.  Will attempt to use `update_boilerplate` instead, but some options are inconsistent."
        )
        self.update_boilerplate(backup=True)
        return
