"""
Tests of the `pretext.project` Python API: the `Project` and `Target`
models parsed from ``project.ptx`` manifests, and their build/deploy
behavior.

These tests drive the library directly (no CLI subprocess), using the
example projects in ``tests/examples/projects``:

- ``project_refactor/simple``     -- minimal v2 manifest (web/print/runestone)
- ``project_refactor/elaborate``  -- v2 manifest exercising every attribute
- ``project_refactor/legacy``     -- v1 (legacy) manifest
- ``project_refactor/assets``     -- targets for asset-table comparison
- ``division``                    -- a book and an article whose divisions are
  built one at a time
- others (``xref``, ``xi_pub``, ...) for specific behaviors

The CLI equivalents of these behaviors are tested in ``test_cli.py``.
"""

import importlib.util
import re
import time
from pathlib import Path
from typing import Any, List
import requests
import shutil
import zipfile

import pydantic
import pytest

from pretext import project as pr
from pretext import utils
from pretext.resources import resource_base_path

from .common import EXAMPLES_DIR, check_installed

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
HAS_XELATEX = check_installed(["xelatex", "--version"])


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Note: several tests are skipped, since xelatex wasn't installed.",
)
def test_note_if_no_xelatex() -> None:
    """Not a real test: shows up as a *skip* in the report when xelatex is
    missing, alerting the developer that pdf assertions are being skipped."""
    pass


def test_defaults(tmp_path: Path) -> None:
    """A Project created programmatically (no manifest) uses the documented
    default paths, and its targets default to the bundled publication file,
    xelatex pdf generation, and local asymptote generation."""
    # This test fails if there happens to be a publication.ptx in publication/. So, switch to a clean directory to avoid this.
    with utils.working_directory(tmp_path):
        ts = ("web", "html"), ("print", "pdf")
        ts_dict = {}
        project = pr.Project(ptx_version="2")
        for t in ts:
            ts_dict[t[0]] = project.new_target(*t)
        assert project._path == Path.cwd() / Path("project.ptx")
        assert project.source == Path("source")
        assert project.publication == Path("publication")
        assert project.output_dir == Path("output")
        assert project.site == Path("site")
        assert project.xsl == Path("xsl")
        for t in ts:
            name, format = t
            target = project.get_target(name)
            assert target == ts_dict[name]
            assert target.name == name
            assert target.format == format
            assert target.source == Path("main.ptx")
            assert (
                target.publication
                == resource_base_path() / "templates" / "publication.ptx"
            )
            assert target.output_dir == Path(name)
            assert target.deploy_dir is None
            assert target.xsl is None
            assert target.method == pr.Method.LATEX
            assert target.latex_engine == pr.LatexEngine.XELATEX
            # Deprecated, and unset unless the manifest names it.
            assert target.pdf_method is None
            assert target.stringparams == {}
    # Default asy_method should be "local"
    assert project.asy_method == pr.AsyMethod.LOCAL
    for t in ts:
        name, _ = t
        assert project.get_target(name).asy_method == pr.AsyMethod.LOCAL


def test_serve(tmp_path: Path) -> None:
    """Project.server_process() serves the output directory over HTTP,
    returning 404 before content exists and 200 after."""
    with utils.working_directory(tmp_path):
        port = 12_345
        project = pr.Project(ptx_version="2")
        dir = project.output_dir

        p = project.server_process(port=port)
        p.start()
        time.sleep(1)
        assert not (dir / "index.html").exists()
        r = requests.get(f"http://localhost:{port}/{dir}/index.html")
        assert r.status_code == 404
        dir.mkdir()
        with open(dir / "index.html", "w") as index_file:
            print("<html></html>", file=index_file)
        assert (dir / "index.html").exists()
        r = requests.get(f"http://localhost:{port}/{dir}/index.html")
        assert r.status_code == 200
        p.terminate()


def test_manifest_simple(tmp_path: Path) -> None:
    """Parsing the simple v2 manifest yields its three targets with correct
    formats/platforms, and unspecified settings fall back to the defaults."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert len(project.targets) == 3

        t_web = project.get_target("web")
        assert t_web.format == "html"
        assert t_web.platform == "web"
        assert t_web.deploy_dir is None

        t_print = project.get_target("print")
        assert t_print.format == "pdf"
        assert t_print.platform is None
        assert t_print.deploy_dir is None

        t_rune = project.get_target("rs")
        assert t_rune.format == "html"
        assert t_rune.platform == "runestone"
        assert t_rune.output_dir_abspath().resolve().relative_to(
            project.abspath()
        ) == Path("output/rs")

        assert not project.has_target("foo")

        # When asy-method is not specified, the default should be "local"
        assert project.asy_method == pr.AsyMethod.LOCAL
        assert t_web.asy_method == pr.AsyMethod.LOCAL
        assert t_print.asy_method == pr.AsyMethod.LOCAL

        default_project = pr.Project(ptx_version="2")
        assert default_project.site == project.site
        assert default_project.output_dir == project.output_dir
        assert default_project._path == project._path


def test_manifest_simple_build(tmp_path: Path) -> None:
    """Each target of the simple project builds into its own output
    directory: html, runestone (with its manifest), and pdf when xelatex is
    available."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        project.get_target("web").build()
        assert (prj_path / "output" / "web" / "index.html").exists()
        project.get_target("rs").build()
        assert (prj_path / "output" / "rs" / "index.html").exists()
        assert (prj_path / "output" / "rs" / "runestone-manifest.xml").exists()
        if HAS_XELATEX:
            project.get_target("print").build()
            assert (prj_path / "output" / "print" / "main.pdf").exists()


def test_manifest_elaborate(tmp_path: Path) -> None:
    """Parsing the elaborate manifest picks up every customized project- and
    target-level attribute (paths, executables, stringparams, asy-method,
    deploy-dir, output-filename, custom xsl)."""
    prj_path = tmp_path / "elaborate"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "elaborate", prj_path
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert len(project.targets) == 2

        assert project._path == Path("project.ptx").resolve()
        assert project.source == Path("my_ptx_source")
        assert project.publication == Path("dont-touch")
        assert project.output_dir == Path("build", "here")
        assert project.site == Path("my-great-site")
        assert project.xsl == Path("customizations")
        assert project._executables.xelatex == "xelatex"
        # Deprecated executables still parse, but are never handed to core.
        assert project._executables.liblouis == "foobar"
        assert "liblouis" not in project._executables.model_dump()
        assert project.asy_method == "local"

        t_web = project.get_target("web")
        assert t_web.format == "html"
        assert t_web.source == Path("book.ptx")
        assert t_web.publication == Path("publication.ptx")
        assert t_web.output_dir == Path("web")
        assert t_web.output_dir_abspath().relative_to(project.abspath()) == Path(
            "build/here/web"
        )
        assert t_web.deploy_dir == Path("")
        assert t_web.xsl == Path("silly.xsl")
        assert t_web.stringparams == {}
        assert t_web.asy_method == "server"
        # assert sorted(t_web.server, key=lambda k: k.name) == [
        #    pr.Server(name="asy", url="http://example1.com"),  # type: ignore
        #    pr.Server(name="sage", url="http://example2.com"),  # type: ignore
        # ]

        t_print = project.get_target("print")
        assert t_print.format == "pdf"
        assert t_print.source == Path("main.ptx")
        assert t_print.publication == Path("extras", "print.xml")
        assert t_print.output_dir == Path("my-pdf")
        assert t_print.output_dir_abspath().relative_to(project.abspath()) == Path(
            "build/here/my-pdf"
        )
        assert t_print.output_filename == "out.pdf"
        assert t_print.deploy_dir is None
        assert t_print.xsl is None
        assert t_print.stringparams == {
            "foo": "bar",
            "baz": "goo",
        }
        assert t_print.asy_method == "local"
        # assert sorted(t_print.server, key=lambda k: k.name) == [
        #    pr.Server(name="asy", url="http://example3.com"),  # type: ignore
        #    pr.Server(name="sage", url="http://example2.com"),  # type: ignore
        # ]


def test_manifest_elaborate_build(tmp_path: Path) -> None:
    """The elaborate project builds into its customized output locations
    (nested output dir, custom pdf output filename)."""
    prj_path = tmp_path / "elaborate"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "elaborate", prj_path
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        project.get_target("web").build()
        assert (prj_path / "build" / "here" / "web" / "index.html").exists()
        if HAS_XELATEX:
            project.get_target("print").build()
            assert (prj_path / "build" / "here" / "my-pdf" / "out.pdf").exists()


def test_manifest_legacy() -> None:
    """A v1 (legacy) manifest is parsed into the modern model: targets,
    paths, pdf methods, stringparams, and executables all carry over."""
    prj_path = EXAMPLES_DIR / "projects" / "project_refactor" / "legacy"
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert len(project.targets) == 3

        assert project._executables.xelatex == "xelatex"
        # Deprecated executables still parse, but are never handed to core.
        assert project._executables.liblouis == "foobar"
        assert "liblouis" not in project._executables.model_dump()
        # Executables the legacy format has no element for fall back to their
        # modern defaults, so core is never handed a short dict.
        assert project._executables.model_dump()["jing"] == "jing"
        assert project._executables.model_dump()["mermaid"] == "mmdc"

        t_html = project.get_target("html")
        assert t_html is not None
        assert t_html.format == "html"
        assert t_html.source_abspath() == project.abspath() / Path("source", "main.ptx")
        assert t_html.publication_abspath() == project.abspath() / Path(
            "publication", "publication.ptx"
        )
        assert t_html.output_dir_abspath() == project.abspath() / Path("output", "html")
        assert t_html.latex_engine == "xelatex"
        assert t_html.stringparams == {"one": "uno", "two": "dos"}

        t_latex = project.get_target("latex")
        assert t_latex.format == "latex"
        assert t_latex.source == Path("source", "main.ptx")
        assert t_latex.publication == Path("publication", "publication.ptx")
        assert t_latex.output_dir == Path("output", "latex")
        assert t_latex.latex_engine == "xelatex"

        t_pdf = project.get_target("pdf")
        assert t_pdf.format == "pdf"
        assert t_pdf.source == Path("source", "main.ptx")
        assert t_pdf.publication == Path("publication", "publication.ptx")
        assert t_pdf.output_dir == Path("output", "pdf")
        assert t_pdf.latex_engine == "pdflatex"
        assert t_pdf.method == pr.Method.LATEX

        assert not project.has_target("foo")

        assert project._executables.latex == "latex1"


def test_manifest_legacy_wrong() -> None:
    """Repeat of test_manifest_legacy with a manifest containing extra,
    unknown elements: legacy parsing ignores them instead of failing.
    (Contrast with v2 manifests, where extras raise -- see test_validation.)"""
    prj_path = EXAMPLES_DIR / "projects" / "project_refactor" / "legacy_extra"
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert len(project.targets) == 3

        assert project._executables.xelatex == "xelatex"
        # Deprecated executables still parse, but are never handed to core.
        assert project._executables.liblouis == "foobar"
        assert "liblouis" not in project._executables.model_dump()
        # Executables the legacy format has no element for fall back to their
        # modern defaults, so core is never handed a short dict.
        assert project._executables.model_dump()["jing"] == "jing"
        assert project._executables.model_dump()["mermaid"] == "mmdc"

        t_html = project.get_target("html")
        assert t_html is not None
        assert t_html.format == "html"
        assert t_html.source_abspath() == project.abspath() / Path("source", "main.ptx")
        assert t_html.publication_abspath() == project.abspath() / Path(
            "publication", "publication.ptx"
        )
        assert t_html.output_dir_abspath() == project.abspath() / Path("output", "html")
        assert t_html.latex_engine == "xelatex"
        assert t_html.stringparams == {"one": "uno", "two": "dos"}

        t_latex = project.get_target("latex")
        assert t_latex.format == "latex"
        assert t_latex.source == Path("source", "main.ptx")
        assert t_latex.publication == Path("publication", "publication.ptx")
        assert t_latex.output_dir == Path("output", "latex")
        assert t_latex.latex_engine == "xelatex"

        t_pdf = project.get_target("pdf")
        assert t_pdf.format == "pdf"
        assert t_pdf.source == Path("source", "main.ptx")
        assert t_pdf.publication == Path("publication", "publication.ptx")
        assert t_pdf.output_dir == Path("output", "pdf")
        assert t_pdf.latex_engine == "pdflatex"
        assert t_pdf.method == pr.Method.LATEX

        assert not project.has_target("foo")

        assert project._executables.latex == "latex1"


def test_executables_match_core() -> None:
    """The executables handed to core are the keys the core script's
    `pretext.cfg` declares -- no missing key (core looks these up in a plain
    dict) and no vestigial extras.

    `lualatex` is the one intentional addition: `set_executables()` replaces
    core's dict outright, so an engine absent here is unreachable from the CLI
    no matter what `pretext.cfg` says.  Core's own cfg should grow the same
    line, at which point this exception disappears."""
    assert set(pr.Executables().model_dump()) == {
        "latex",
        "pdflatex",
        "xelatex",
        "lualatex",
        "asy",
        "mermaid",
        "sage",
        "pdfeps",
        "node",
        "perl",
        "fop",
        "jing",
    }


def test_executables_jing_from_manifest(tmp_path: Path) -> None:
    """A `jing` in executables.ptx reaches core, so a user whose jing is off the
    search path (or is a `java -jar ...` command) can point the CLI at it."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    (prj_path / "executables.ptx").write_text(
        '<executables jing="java -jar /opt/jing.jar"/>'
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert project._executables.jing == "java -jar /opt/jing.jar"
        # `model_dump()` is what `init_core()` hands to core, options and all.
        assert project._executables.model_dump()["jing"] == "java -jar /opt/jing.jar"


def test_validate_source_salve_engine_swaps_and_restores_jing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The salve engine reaches core by standing in for the `jing` executable,
    and the project's own executables are restored once validation is done (so
    a later build isn't left pointing at the shim)."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.get_target()

        handed_to_core = []
        monkeypatch.setattr(
            pr.utils, "salve_shim_command", lambda: ["node", "/x/shim.mjs"]
        )
        monkeypatch.setattr(
            pr.core, "set_executables", lambda d: handed_to_core.append(dict(d))
        )
        monkeypatch.setattr(pr.core, "validate", lambda **kwargs: None)

        target.validate_source(engine="salve")

        assert handed_to_core[0]["jing"] == "node /x/shim.mjs"
        assert handed_to_core[-1]["jing"] == "jing"


def test_validate_source_salve_unavailable_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no usable shim, validation reports that it could not run (exit 2 at
    the CLI) instead of falling back to jing and quietly testing the wrong thing."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()

        monkeypatch.setattr(pr.utils, "salve_shim_command", lambda: None)

        def _unreachable(**kwargs: object) -> None:
            raise AssertionError("core.validate should not be called")

        monkeypatch.setattr(pr.core, "validate", _unreachable)
        assert project.get_target().validate_source(engine="salve") is None


def test_validate_source_counts_experimental_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Core reports the experimental constructs in use alongside the problems,
    under the check "experimental". Those are not failures, so they are counted
    separately from the messages that make `pretext validate` exit non-zero."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    banner = "=" * 70
    report_lines = [
        "Validation Report",
        "    check:  a short name for the check (described in the preamble)",
        banner,
        'element "p" not allowed here',
        "    check: schema",
        "",
        'element "notation" not allowed here',
        "    check: experimental",
        "",
        "PTX:WARNING: a check no schema can express",
        "    check: some-plus-check-id",
        "",
    ]

    def _fake_validate(**kwargs: Any) -> str:
        report = Path(kwargs["dest_dir"]) / "main-validation.txt"
        report.write_text("\n".join(report_lines), encoding="utf-8")
        return str(report)

    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        monkeypatch.setattr(pr.core, "validate", _fake_validate)
        result = project.get_target().validate_source()
        assert result is not None
        # The two real messages count, each at its own severity; the
        # experimental construct and the preamble's description of the
        # "check:" field do not.
        assert result.counts == {"error": 1, "warning": 1, "advice": 0}
        assert result.experimental == 1


def test_validate_source_passes_report_form_to_core(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report form is core's, and separate from the method: it shapes the
    report, while the method says where the jing runs happen. A terse report is
    one tab-separated message per line, counted by its fourth field."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    handed_to_core = {}

    def _fake_validate(**kwargs: Any) -> str:
        handed_to_core.update(kwargs)
        report = Path(kwargs["dest_dir"]) / "main-validation.txt"
        report.write_text(
            "main.ptx\t/pretext/article[1]\t12\tschema\tnot allowed here\n"
            "main.ptx\t/pretext/article[1]/notation[1]\t20\texperimental\tnew markup\n",
            encoding="utf-8",
        )
        return str(report)

    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        monkeypatch.setattr(pr.core, "validate", _fake_validate)
        result = project.get_target().validate_source(
            method="server", report_form="terse"
        )

    assert handed_to_core["method"] == "server"
    assert handed_to_core["report_form"] == "terse"
    assert result is not None
    assert (result.message_count, result.experimental) == (1, 1)


@pytest.mark.parametrize("report_name", ["main-validation.txt", "current-report.txt"])
def test_validate_source_uses_current_report_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, report_name: str
) -> None:
    """Use the report returned by core, not a name reconstructed by the CLI."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    dest_dir = tmp_path / "reports"
    dest_dir.mkdir()
    previous = dest_dir / "main-validation.txt"
    previous.write_text(
        "main.ptx\t/article[1]\t1\tschema\told message", encoding="utf-8"
    )

    def _fake_validate(**kwargs: Any) -> str:
        report = Path(kwargs["dest_dir"]) / report_name
        report.write_text(
            "main.ptx\t/article[1]\t2\tnew-check\tPTX:WARNING: new message",
            encoding="utf-8",
        )
        return str(report)

    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        monkeypatch.setattr(pr.core, "validate", _fake_validate)
        result = project.get_target().validate_source(
            dest_dir=dest_dir, report_form="terse"
        )

    assert result is not None
    assert result.report == dest_dir / report_name
    assert result.counts == {"error": 0, "warning": 1, "advice": 0}
    if report_name != previous.name:
        assert previous.read_text(encoding="utf-8").endswith("old message")


@pytest.mark.parametrize("previous_report_exists", [False, True])
def test_validate_source_ignores_old_report_when_core_writes_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, previous_report_exists: bool
) -> None:
    """A missing current report must not be replaced by an earlier run's report."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        previous = project.logs_abspath() / "main-validation.txt"
        if previous_report_exists:
            previous.parent.mkdir(parents=True, exist_ok=True)
            previous.write_text("Validation Report\n(no messages)", encoding="utf-8")

        monkeypatch.setattr(pr.core, "validate", lambda **kwargs: None)
        assert project.get_target().validate_source() is None

        if previous_report_exists:
            assert (
                previous.read_text(encoding="utf-8")
                == "Validation Report\n(no messages)"
            )


def test_executables_deprecated_and_unknown() -> None:
    """Executables core no longer uses are accepted (older `executables.ptx`
    files must keep parsing) but withheld from core; genuinely unknown ones
    are still rejected, so typos don't pass silently."""
    execs = pr.Executables(liblouis="file2brl", pdfsvg="pdf2svg", pdfpng="convert")
    assert "liblouis" not in execs.model_dump()
    assert "pdfsvg" not in execs.model_dump()
    assert "pdfpng" not in execs.model_dump()

    with pytest.raises(pydantic.ValidationError):
        pr.Executables(jjing="typo")  # type: ignore[call-arg]


def test_html_build_permissions(tmp_path: Path) -> None:
    """HTML output is world-readable (0o755+), so it can be served directly
    from a web root."""
    prj_path = tmp_path / "hello"
    shutil.copytree(TEMPLATES_DIR / "hello", prj_path)
    with utils.working_directory(prj_path):
        p = pr.Project(ptx_version="2")
        p.new_target("web", "html").build()
        assert (prj_path / "output" / "web").exists()
        assert (prj_path / "output" / "web").stat().st_mode % 0o1000 >= 0o755


def test_subset_build(tmp_path: Path) -> None:
    """Building with an xmlid produces output only for that subtree."""
    prj_path = tmp_path / "elaborate"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "elaborate", prj_path
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.get_target("web")
        target.build(xmlid="sec-first")
        assert (target.output_dir_abspath() / "sec-first.html").exists()
        assert not (target.output_dir_abspath() / "index.html").exists()


def test_zip_build(tmp_path: Path) -> None:
    """An html target with zip compression produces a single zip file
    instead of a website directory."""
    prj_path = tmp_path / "elaborate"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "elaborate", prj_path
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.get_target("web")
        target.compression = pr.Compression.ZIP
        target.build()
        assert (target.output_dir_abspath() / "book.zip").exists()
        assert not (target.output_dir_abspath() / "index.html").exists()


def test_xinclude_publication_build(tmp_path: Path) -> None:
    """A publication file assembled via xinclude is honored (here it sets a
    custom external assets directory), and the target still builds."""
    prj_path = tmp_path / "xi_pub"
    shutil.copytree(EXAMPLES_DIR / "projects" / "xi_pub", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.get_target("web")
        assert target.external_dir_abspath() == (prj_path / "assets").resolve()
        target.build()
        assert (target.output_dir_abspath() / "index.html").exists()


def test_asset_table(tmp_path: Path) -> None:
    """Asset tables (hashes of asset source, used to decide what needs
    regenerating) are equal exactly when two targets share asset-relevant
    settings."""
    prj_path = tmp_path / "assets"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "assets", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        web = project.get_target("web")
        same_as_web = project.get_target("same-as-web")
        different_than_web = project.get_target("different-than-web")
        assert web.generate_asset_table() == same_as_web.generate_asset_table()
        assert web.generate_asset_table() != different_than_web.generate_asset_table()


def test_deploy(tmp_path: Path) -> None:
    """The deploy/deploy-dir attribute permutations determine to_deploy()
    and the deploy directory name; then a staged deployment of the elaborate
    project lands its deployable target plus the static site landing page."""
    # check permutations of deploy / deploy-dir
    project = pr.Project(ptx_version="2")

    t = project.new_target(
        name="none-deploy-none-dir",
        format="html",
    )
    assert not t.to_deploy()
    assert t.deploy_dir_relpath().name == t.name

    t = project.new_target(
        name="no-deploy-none-dir",
        format="html",
        deploy="no",
    )
    assert not t.to_deploy()
    assert t.deploy_dir_relpath().name == t.name

    t = project.new_target(
        name="yes-deploy-none-dir",
        format="html",
        deploy="yes",
    )
    assert t.to_deploy()
    assert t.deploy_dir_relpath().name == t.name

    t = project.new_target(
        name="none-deploy-custom-dir",
        format="html",
        deploy_dir="custom",
    )
    assert t.to_deploy()
    assert t.deploy_dir_relpath().name == "custom"

    t = project.new_target(
        name="no-deploy-custom-dir",
        format="html",
        deploy="no",
        deploy_dir="custom",
    )
    assert not t.to_deploy()
    assert t.deploy_dir_relpath().name == "custom"

    t = project.new_target(
        name="yes-deploy-custom-dir",
        format="html",
        deploy="yes",
        deploy_dir="custom",
    )
    assert t.to_deploy()
    assert t.deploy_dir_relpath().name == "custom"

    # check elaborate settings
    prj_path = tmp_path / "elaborate"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "elaborate", prj_path
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert project.get_target("web").to_deploy()
        assert not project.get_target("print").to_deploy()
        project.get_target("web").build()
        assert (prj_path / "build" / "here" / "web" / "index.html").exists()
        project.deploy(stage_only=True)
        assert (prj_path / "build" / "here" / "staging" / "index.html").exists()
        assert (
            "hi mom"
            in (prj_path / "build" / "here" / "staging" / "index.html").read_text()
        )


@pytest.mark.skipif(
    importlib.util.find_spec("pelican") is None, reason="pelican is not installed"
)
@pytest.mark.parametrize(
    "visibilities, expected",
    [
        ([None], None),
        (["bogus"], None),
        (["public"], "index, follow"),
        (["unlisted"], "noindex, nofollow"),
        ([None, "public"], "index, follow"),
        (["public", "unlisted"], "noindex, nofollow"),
    ],
)
def test_stage_site_visibility(
    tmp_path: Path, visibilities: list[str | None], expected: str | None
) -> None:
    """The landing site Pelican generates carries the robots "meta" element
    core puts on a publication's pages for `html/@visibility`: unlisted if any
    deployed target is unlisted, else public if any is public, else none."""
    prj_path = tmp_path / "visibility"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    targets = ""
    for i, visibility in enumerate(visibilities):
        html = "<html/>" if visibility is None else f'<html visibility="{visibility}"/>'
        (prj_path / "publication" / f"pub{i}.ptx").write_text(
            f"<publication>{html}</publication>"
        )
        targets += (
            f'<target name="web{i}" format="html" deploy="yes" '
            + f'publication="pub{i}.ptx"/>'
        )
    (prj_path / "project.ptx").write_text(
        f'<project ptx-version="2"><targets>{targets}</targets></project>'
    )
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        assert project.deploy_strategy() == "pelican_default"
        # Nothing is built: staging skips the targets and still makes the site.
        project.stage_deployment()
        index = (project.stage_abspath() / "index.html").read_text()
    robots = re.findall(r'<meta name="robots" content="([^"]*)"', index)
    assert robots == ([] if expected is None else [expected])


def test_deploy_path(tmp_path: Path) -> None:
    """deploy_path() links to the built file for single-file formats
    (pdf/epub) when one can be found, and to the deploy directory otherwise;
    an explicit output_filename always wins."""
    prj_path = tmp_path / "test_deploy_path"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    (prj_path / "project.ptx").unlink()
    with utils.working_directory(prj_path):
        project = pr.Project(ptx_version="2")

        # For PDF target with no output_filename and no output dir: fallback to directory
        t_pdf = project.new_target(name="print", format="pdf", deploy_dir="print-dir")
        assert t_pdf.deploy_path() == Path("print-dir")

        # Simulate a built PDF in the output directory
        pdf_output_dir = t_pdf.output_dir_abspath()
        pdf_output_dir.mkdir(parents=True, exist_ok=True)
        (pdf_output_dir / "main.pdf").touch()

        # deploy_path() should now find the PDF and include it in the path
        assert t_pdf.deploy_path() == Path("print-dir") / "main.pdf"

        # If output_filename is explicitly set, it should take precedence
        t_pdf_explicit = project.new_target(
            name="print-explicit",
            format="pdf",
            deploy_dir="print-dir2",
            output_filename="custom.pdf",
        )
        assert t_pdf_explicit.deploy_path() == Path("print-dir2") / "custom.pdf"

        # For HTML format (directory output), deploy_path() should still return the directory
        t_html = project.new_target(name="web", format="html", deploy_dir="web-dir")
        assert t_html.deploy_path() == Path("web-dir")

        # EPUB target with no output file: fallback to directory
        t_epub = project.new_target(name="epub", format="epub", deploy_dir="epub-dir")
        assert t_epub.deploy_path() == Path("epub-dir")

        # Simulate a built EPUB
        epub_output_dir = t_epub.output_dir_abspath()
        epub_output_dir.mkdir(parents=True, exist_ok=True)
        (epub_output_dir / "book.epub").touch()

        assert t_epub.deploy_path() == Path("epub-dir") / "book.epub"


def test_pdf_method_resolution() -> None:
    """`method` and `latex-engine` resolve independently, and a deprecated
    `pdf-method` folds into whichever of the two the manifest leaves unsaid."""
    project = pr.Project(ptx_version="2")

    # The default route is LaTeX via xelatex, as it has always been.
    t = project.new_target(name="a", format="pdf")
    assert t.method == pr.Method.LATEX
    assert t.latex_engine == pr.LatexEngine.XELATEX

    # `method` selects the route; `latex-engine` still names the engine that
    # compiles `latex-image` assets, which the FO route needs as much as any.
    t = project.new_target(name="b", format="pdf", method="fo")
    assert t.method == pr.Method.FO
    assert t.latex_engine == pr.LatexEngine.XELATEX

    # A deprecated `pdf-method` naming the FO route becomes `method="fo"`.
    t = project.new_target(name="c", format="pdf", pdf_method="pdf-fo")
    assert t.method == pr.Method.FO

    # One naming an engine becomes the LaTeX route with that engine.
    t = project.new_target(name="d", format="pdf", pdf_method="lualatex")
    assert t.method == pr.Method.LATEX
    assert t._document_engine == pr.LatexEngine.LUALATEX

    # `pdf-method` used to set the document's engine while `latex-engine` went
    # on compiling the images.  Manifests that set both keep that split.
    t = project.new_target(
        name="e", format="pdf", pdf_method="pdflatex", latex_engine="xelatex"
    )
    assert t.latex_engine == pr.LatexEngine.XELATEX
    assert t._document_engine == pr.LatexEngine.PDFLATEX

    # When the two disagree, the current attribute wins.
    t = project.new_target(name="f", format="pdf", method="latex", pdf_method="pdf-fo")
    assert t.method == pr.Method.LATEX


def test_fo_method_requires_pdf_format() -> None:
    """Only `format="pdf"` can be built through XSL-FO; core has no FO route to
    a `.tex` file or to slides."""
    project = pr.Project(ptx_version="2")
    for fmt in ("latex", "html", "beamer"):
        with pytest.raises(pydantic.ValidationError):
            project.new_target(name=f"t-{fmt}", format=fmt, method="fo")
    # The deprecated spelling is rejected on the same grounds.
    with pytest.raises(pydantic.ValidationError):
        project.new_target(name="t-legacy", format="latex", pdf_method="pdf-fo")


def test_fo_asset_tables() -> None:
    """The FO route needs every generated image as SVG, and must generate
    `latex-image` itself -- the LaTeX route compiles those inline instead."""
    project = pr.Project(ptx_version="2")
    latex_target = project.new_target(name="print", format="pdf")
    fo_target = project.new_target(name="print-fo", format="pdf", method="fo")

    latex_types, latex_formats = latex_target.asset_tables()
    fo_types, fo_formats = fo_target.asset_tables()

    # The LaTeX route builds no `latex-image` files of its own.
    assert "latex-image" not in latex_types
    assert latex_formats["latex-image"] == []
    # The FO route must, since nothing else will.
    assert "latex-image" in fo_types
    assert fo_formats["latex-image"] == ["svg"]
    # `pretext-fo.xsl` names every generated image `.svg`, so nothing else fits.
    assert all(fmts == ["svg"] for fmts in fo_formats.values()), fo_formats
    # The LaTeX route embeds PDF and PNG instead.
    assert latex_formats["asymptote"] == ["pdf"]
    assert latex_formats["mermaid"] == ["png"]


def test_asset_tables_do_not_mutate_constants() -> None:
    """`--all-formats` overwrites entries in the returned table, so it must be
    a copy: mutating the module constant would leak into every later target."""
    from pretext import constants

    project = pr.Project(ptx_version="2")
    target = project.new_target(name="print", format="pdf")
    _, asset_formats = target.asset_tables()
    asset_formats["asymptote"] = ["all"]
    assert constants.ASSET_FORMATS["pdf"]["asymptote"] == ["pdf"]
    # A second target of the same format is unaffected.
    _, fresh = project.new_target(name="print2", format="pdf").asset_tables()
    assert fresh["asymptote"] == ["pdf"]


def test_validation(tmp_path: Path) -> None:
    """Invalid target configurations (duplicate server names, output options
    that conflict with the format/platform, unknown attributes or elements)
    raise pydantic ValidationErrors instead of being silently accepted."""
    project = pr.Project(ptx_version="2")
    # Verify that repeated server names cause a validation error.
    with pytest.raises(pydantic.ValidationError):
        project.new_target(
            name="test",
            format="html",
            server=[
                pr.Server(name="sage", url="http://test1.com"),  # type: ignore
                pr.Server(name="sage", url="http://test2.com"),  # type: ignore
            ],
        )

    # An output-filename should cause a validation error for specific project types.
    with pytest.raises(pydantic.ValidationError):
        project.new_target(name="test", format="html", output_filename="not-allowed")
    with pytest.raises(pydantic.ValidationError):
        project.new_target(
            name="test",
            format="html",
            platform="runestone",
            output_filename="not-allowed",
        )
    with pytest.raises(pydantic.ValidationError):
        project.new_target(
            name="test", format="html", platform="runestone", output_dir="not-allowed"
        )
    with pytest.raises(pydantic.ValidationError):
        project.new_target(name="test", format="pdf", compression="zip")
    with pytest.raises(pydantic.ValidationError):
        project.new_target(name="test", format="pdf", platform="runestone")
    with pytest.raises(pydantic.ValidationError):
        project.new_target(name="test", format="html", stringparamz="oops")

    # Validation should catch extra elements or attributes in this project file.
    prj_path = tmp_path / "simple_extra_attribute"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "simple_extra_attribute",
        prj_path,
    )
    with utils.working_directory(prj_path):
        with pytest.raises(pydantic.ValidationError):
            pr.Project.parse()

    prj_path = tmp_path / "simple_extra_element"
    shutil.copytree(
        EXAMPLES_DIR / "projects" / "project_refactor" / "simple_extra_element",
        prj_path,
    )
    with utils.working_directory(prj_path):
        with pytest.raises(pydantic.ValidationError):
            pr.Project.parse()


def test_latex_build(tmp_path: Path) -> None:
    """A latex-format target builds a .tex file (no LaTeX engine needed,
    unlike the pdf format)."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.new_target("tex", "latex")
        target.build()
        assert (prj_path / "output" / "tex" / "main.tex").exists()


def test_latex_build_output_filename(tmp_path: Path) -> None:
    """A latex-format target with an output-filename writes its .tex under
    that name, not the source's."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.new_target("tex", "latex", output_filename="book.tex")
        target.build()
        assert (prj_path / "output" / "tex" / "book.tex").exists()
        assert not (prj_path / "output" / "tex" / "main.tex").exists()


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Skipped since xelatex isn't found.",
)
def test_pdf_latex_source_output_filename(tmp_path: Path) -> None:
    """A pdf target that keeps its LaTeX source still names its PDF by
    output-filename."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.new_target(
            "book", "pdf", output_filename="book.pdf", latex_source="yes"
        )
        target.build()
        assert (prj_path / "output" / "book" / "book.pdf").exists()
        assert not (prj_path / "output" / "book" / "main.pdf").exists()
        assert (prj_path / "output" / "book" / "main.tex").exists()


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Skipped since xelatex isn't found (needed for the epub cover).",
)
def test_epub_build(tmp_path: Path) -> None:
    """An epub-format target builds a single .epub file."""
    prj_path = tmp_path / "simple"
    shutil.copytree(EXAMPLES_DIR / "core" / "examples" / "epub", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project(ptx_version="2", source=Path(""), publication=Path(""))
        target = project.new_target(
            "ebook",
            "epub",
            source=Path("epub-sampler.xml"),
            publication=Path("publication.xml"),
        )
        target.build()
        assert (prj_path / "output" / "ebook" / "epub-sampler.epub").exists()


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Skipped since xelatex isn't found.",
)
@pytest.mark.skip(reason="Temporarily disabled until docker image gets beamer.cls")
def test_beamer_build(tmp_path: Path) -> None:
    """A beamer-format target converts a `<slideshow>` source (the
    slideshow template's `beamer` target) into a LaTeX/Beamer PDF, using
    the same source as the revealjs `slides` target.

    Unlike the CLI (see the skipped `test_slideshow_beamer` in
    `test_cli.py`), calling `Target.build()` directly does not raise just
    because the build logged an error, so this passes even though core
    currently logs a `PTX:ERROR: Table of Contents level ... not
    determined` for `<slideshow>` roots (a known gap in
    `pretext-latex-common.xsl`; see the comment above `test_slideshow` in
    `test_cli.py`).
    """
    prj_path = tmp_path / "slideshow"
    shutil.copytree(TEMPLATES_DIR / "slideshow", prj_path)
    with utils.working_directory(prj_path):
        project = pr.Project.parse()
        target = project.get_target("beamer")
        assert target.format == "beamer"
        target.build()
        assert (prj_path / "output" / "beamer" / "slides.pdf").exists()


def test_no_knowls(tmp_path: Path) -> None:
    """Building with no_knowls=True replaces knowled cross-references with
    plain hyperlinks (used when previewing individual sections)."""
    prj_path = tmp_path / "xref"
    shutil.copytree(EXAMPLES_DIR / "projects" / "xref", prj_path)
    with utils.working_directory(prj_path):
        target = pr.Project.parse().get_target("web")
        target.build()
        with open(Path("output") / "web" / "article.html") as article_file:
            contents = article_file.read()
            assert "data-knowl" in contents
        target.build(no_knowls=True)
        with open(Path("output") / "web" / "article.html") as article_file:
            contents = article_file.read()
            assert "data-knowl" not in contents


def test_stage(tmp_path: Path) -> None:
    """stage_deployment() picks the right strategy as the project changes:
    a lone default target stages directly; marking targets deployable adds a
    pelican-generated landing page; a site/ directory switches to static;
    and a site.ptx there switches to a pelican_custom site."""
    prj_path = tmp_path / "test_stage"
    shutil.copytree(EXAMPLES_DIR / "projects" / "project_refactor" / "simple", prj_path)
    (prj_path / "project.ptx").unlink()
    with utils.working_directory(prj_path):
        project = pr.Project(ptx_version="2")

        project.new_target(name="web", format="html").build()
        project.new_target(name="web2", format="html").build()
        project.new_target(name="web3", format="html").build()

        assert project.deploy_strategy() == "default_target"
        project.stage_deployment()
        assert project.stage_abspath().exists()
        assert (project.stage_abspath() / "article-id.html").exists()
        shutil.rmtree(project.stage_abspath())

        project.get_target(name="web2").deploy = "yes"
        assert project.deploy_strategy() == "pelican_default"
        project.stage_deployment()
        assert project.stage_abspath().exists()
        assert (project.stage_abspath() / "index.html").exists()
        assert (project.stage_abspath() / "web2" / "article-id.html").exists()
        shutil.rmtree(project.stage_abspath())

        project.site_abspath().mkdir()
        (project.site_abspath() / "foo.html").touch()
        assert project.deploy_strategy() == "static"
        project.stage_deployment()
        assert project.stage_abspath().exists()
        assert (project.stage_abspath() / "foo.html").exists()
        assert (project.stage_abspath() / "web2" / "article-id.html").exists()
        shutil.rmtree(project.stage_abspath())

        (project.site_abspath() / "site.ptx").touch()
        with open(project.site_abspath() / "site.ptx", "w") as f:
            print(
                "<site><ptx-site-description>foobar</ptx-site-description></site>",
                file=f,
            )
        assert project.deploy_strategy() == "pelican_custom"
        project.stage_deployment()
        assert project.stage_abspath().exists()
        assert (project.stage_abspath() / "index.html").exists()
        with open(project.stage_abspath() / "index.html", "r") as f:
            assert "foobar" in f.read()
        assert (project.stage_abspath() / "web2" / "article-id.html").exists()
        shutil.rmtree(project.stage_abspath())


# Formatting references needs the journals' Citation Style Language styles,
# which come from the optional "citeproc-py-styles" package.
requires_csl_styles = pytest.mark.skipif(
    importlib.util.find_spec("citeproc_styles") is None,
    reason="citeproc-py-styles is not installed",
)


def test_publication_csl_settings(tmp_path: Path) -> None:
    """A publication file's journal name and CSL style are read back, and
    either one on its own counts as opting into CSL styles."""
    prj_path = tmp_path / "journal-bibliography"
    shutil.copytree(EXAMPLES_DIR / "projects" / "journal-bibliography", prj_path)
    publication = prj_path / "publication.xml"
    with utils.working_directory(prj_path):
        target = pr.Project.parse().get_target("web")
        assert target.publication_csl_settings() == ("bull-amer-math-soc", None)
        assert target.publication_uses_csl()

        # a style of the publisher's own, and no journal
        publication.write_text(
            publication.read_text().replace(
                '<journal name="bull-amer-math-soc"/>',
                '<citation-stylesheet-language style="harvard-cite-them-right"/>',
            )
        )
        target = pr.Project.parse().get_target("web")
        assert target.publication_csl_settings() == (None, "harvard-cite-them-right")
        assert target.publication_uses_csl()

        # a journal without a style of its own does not opt in
        publication.write_text(
            publication.read_text().replace(
                '<citation-stylesheet-language style="harvard-cite-them-right"/>',
                '<journal name="electron-j-combin"/>',
            )
        )
        target = pr.Project.parse().get_target("web")
        assert target.publication_csl_settings() == ("electron-j-combin", None)
        assert not target.publication_uses_csl()

        # neither: the feature stays out of the way
        publication.write_text(
            publication.read_text().replace('<journal name="electron-j-combin"/>', "")
        )
        target = pr.Project.parse().get_target("web")
        assert target.publication_csl_settings() == (None, None)
        assert not target.publication_uses_csl()


def test_references_asset_hash(tmp_path: Path) -> None:
    """The references hash covers the bibliography, the citations, and the
    style that formats them: each changes it, and nothing else does."""
    prj_path = tmp_path / "journal-bibliography"
    shutil.copytree(EXAMPLES_DIR / "projects" / "journal-bibliography", prj_path)
    source = prj_path / "source" / "main.ptx"
    publication = prj_path / "publication.xml"
    source_text, publication_text = source.read_text(), publication.read_text()

    def references_hash() -> Any:
        with utils.working_directory(prj_path):
            return (
                pr.Project.parse()
                .get_target("web")
                .generate_asset_table()["references"]
            )

    original = references_hash()
    assert references_hash() == original

    # an edited bibliography entry
    source.write_text(
        source_text.replace("<family>Judson</family>", "<family>Judsen</family>")
    )
    assert references_hash() != original
    source.write_text(source_text)

    # an added citation, with every "biblio" untouched
    source.write_text(
        source_text.replace(
            "<title>References</title>",
            '<title>References</title><p><xref ref="biblio-lay"/></p>',
        )
    )
    assert references_hash() != original
    source.write_text(source_text)

    # a different journal, with the source untouched
    publication.write_text(
        publication_text.replace("bull-amer-math-soc", "ann-pure-appl-logic")
    )
    assert references_hash() != original
    publication.write_text(publication_text)

    assert references_hash() == original


def test_references_need_opting_in(tmp_path: Path) -> None:
    """Without a journal or a style in the publication file, references are
    left alone: nothing is generated and the build is undisturbed."""
    prj_path = tmp_path / "journal-bibliography"
    shutil.copytree(EXAMPLES_DIR / "projects" / "journal-bibliography", prj_path)
    publication = prj_path / "publication.xml"
    publication.write_text(
        publication.read_text().replace('<journal name="bull-amer-math-soc"/>', "")
    )
    with utils.working_directory(prj_path):
        target = pr.Project.parse().get_target("web")
        target.generate_assets(requested_asset_types=["references"])
        assert not (target.generated_dir_abspath() / "references").exists()


@requires_csl_styles
def test_journal_selects_bibliography_style(tmp_path: Path) -> None:
    """Naming a journal formats the bibliography in that journal's style,
    with no other setting: the generated file records the style, and the
    built HTML carries the formatted entries and citations."""
    prj_path = tmp_path / "journal-bibliography"
    shutil.copytree(EXAMPLES_DIR / "projects" / "journal-bibliography", prj_path)
    with utils.working_directory(prj_path):
        target = pr.Project.parse().get_target("web")
        target.build()

        generated = (
            target.generated_dir_abspath() / "references" / "csl-bibliography.xml"
        )
        assert 'csl-style-file="american-mathematical-society-numeric"' in (
            generated.read_text()
        )

        # numeric citations, in a style that orders entries by citation
        references = (
            target.output_dir_abspath() / "references-backmatter.html"
        ).read_text()
        assert "Lay, David C." in references
        section = (target.output_dir_abspath() / "sec-one.html").read_text()
        assert "[1]" in section


@requires_csl_styles
def test_publisher_style_outranks_journal(tmp_path: Path) -> None:
    """A style named in the publication file is used in place of the one the
    journal would supply."""
    prj_path = tmp_path / "journal-bibliography"
    shutil.copytree(EXAMPLES_DIR / "projects" / "journal-bibliography", prj_path)
    publication = prj_path / "publication.xml"
    publication.write_text(
        publication.read_text().replace(
            '<journal name="bull-amer-math-soc"/>',
            '<journal name="bull-amer-math-soc"/>'
            '<citation-stylesheet-language style="harvard-cite-them-right"/>',
        )
    )
    with utils.working_directory(prj_path):
        target = pr.Project.parse().get_target("web")
        target.build()
        generated = (
            target.generated_dir_abspath() / "references" / "csl-bibliography.xml"
        )
        assert 'csl-style-file="harvard-cite-them-right"' in generated.read_text()


# Targets that build divisions of their source: one division at a time
# =====================================================================
#
# The `division` example is a book (`main.ptx`) and the same document as an
# article (`article.ptx`).  Divisions, blocks, tables and numbered equations
# each appear both inside a division that gets built and ahead of it, so a
# number that restarts from one shows up as a wrong number.


@pytest.fixture
def division_project(tmp_path: Path) -> Path:
    """Copy the `division` example project into tmp_path and return its root."""
    prj_path = tmp_path / "division"
    shutil.copytree(EXAMPLES_DIR / "projects" / "division", prj_path)
    return prj_path


def test_division_format_restrictions() -> None:
    """A target can build divisions as HTML (off the Runestone
    platform), as LaTeX, or as a PDF made through LaTeX; any other
    combination is rejected when the target is made."""
    project = pr.Project(ptx_version="2")
    assert project.new_target("a", "latex", divisions="x").divisions == "x"
    assert project.new_target("b", "pdf", divisions="x").divisions == "x"
    assert project.new_target("c", "html", divisions="x").divisions == "x"
    with pytest.raises(pydantic.ValidationError):
        project.new_target("d", "pdf", method="fo", divisions="x")
    with pytest.raises(pydantic.ValidationError):
        project.new_target("e", "html", platform="runestone", divisions="x")
    with pytest.raises(pydantic.ValidationError):
        project.new_target("f", "epub", divisions="x")


def test_division_must_be_able_to_stand_alone(division_project: Path) -> None:
    """Building stops with an explanation when `division` names nothing in
    the source, or names something that is not a division."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        missing = project.new_target("missing", "latex", divisions="no-such-id")
        with pytest.raises(ValueError, match="no element of the source"):
            missing.build(generate=False)
        block = project.new_target("block", "latex", divisions="thm-key")
        with pytest.raises(ValueError, match='is a "theorem"'):
            block.build(generate=False)


def test_division_latex_build(division_project: Path) -> None:
    """A target with `divisions` writes a file named for the division, holding the
    division and nothing from the rest of the document, with LaTeX's
    counters set so the division keeps its number from the whole book."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.get_target("week2")
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        assert not (out_dir / "main.tex").exists()
        tex = (out_dir / "ws-week2.tex").read_text(encoding="utf-8")
    assert "Week 2 Exercises" in tex
    # other divisions, earlier and later, are gone
    assert "Week 1 Exercises" not in tex
    assert "Key Fact" not in tex
    assert "Exam 1" not in tex
    # an ancestor is not printed: no heading for the enclosing chapter
    assert "{Weekly Assignments}" not in tex
    # Worksheet 2.3: chapter 2, and the section counter one short of 3
    assert "\\setcounter{chapter}{2}" in tex
    assert "\\setcounter{section}{2}" in tex


def test_division_alone_is_still_a_set(division_project: Path) -> None:
    """A target that selects one division behaves as one that selects many:
    the output is named for the division, and an `output-filename` names a
    zip of all the outputs, so it cannot name the one output itself."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        with pytest.raises(pydantic.ValidationError, match="must end in"):
            project.new_target(
                "named", "latex", divisions="exam1", output_filename="first-exam.tex"
            )
        target = project.new_target(
            "one", "latex", divisions="exam1", output_filename="exams.zip"
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        assert (out_dir / "exam1.tex").exists()
        with zipfile.ZipFile(out_dir / "exams.zip") as bundle:
            assert bundle.namelist() == ["exam1.tex"]


@pytest.mark.parametrize("latest", [False, True])
def test_latest_runestone_reaches_core(
    division_project: Path, monkeypatch: pytest.MonkeyPatch, latest: bool
) -> None:
    """`latest_runestone` reaches core for a whole document, for divisions
    built as directories or as packages, and for a slideshow."""
    requests_latest = []

    def record(**kwargs: Any) -> None:
        requests_latest.append(kwargs["ext_rs_methods"].keywords["use_latest"])

    monkeypatch.setattr(pr.core, "html", record)
    monkeypatch.setattr(pr.core, "revealjs", record)
    monkeypatch.setattr(utils, "package_division_html", lambda *a, **k: None)
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        for target in (
            project.new_target("whole", "html"),
            project.new_target("pages", "html", divisions="exam1"),
            project.new_target(
                "packages", "html", divisions="exam1", compression="scorm"
            ),
            project.new_target("slides", "revealjs"),
        ):
            target.build(generate=False, latest_runestone=latest)
    assert requests_latest == [latest] * 4


def test_division_outward_xref(division_project: Path) -> None:
    """A cross-reference to something outside the division keeps its text
    and number, written out literally, and makes no link or lookup that
    the division's own document could not satisfy."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.get_target("exam1")
        target.build(generate=False)
        tex = (target.output_dir_abspath() / "exam1.tex").read_text(encoding="utf-8")
    # the theorem is 1.1.1 in the whole book, and is not in this document
    assert re.search(r"Theorem~\{\\xreffont 1\.1\.1\}", tex)
    assert "thm-key" not in tex


def test_division_article_title(division_project: Path) -> None:
    """An article would print a title block and then the division's own
    heading, with the same words; the title block is switched off."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.get_target("exam2-article")
        target.build(generate=False)
        tex = (target.output_dir_abspath() / "exam2.tex").read_text(encoding="utf-8")
    assert "\\renewcommand{\\maketitle}{}" in tex


def test_division_counters_continue(division_project: Path) -> None:
    """Counters that run across sibling divisions pick up where the earlier
    siblings left them.  In the article, blocks and equations are numbered
    through the enclosing section, which the divisions share."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        exam = project.get_target("exam2-article")
        exam.build(generate=False)
        exam_tex = (exam.output_dir_abspath() / "exam2.tex").read_text(encoding="utf-8")
        week = project.new_target(
            "week2-article", "latex", source="article.ptx", divisions="ws-week2"
        )
        week.build(generate=False)
        week_tex = (week.output_dir_abspath() / "ws-week2.tex").read_text(
            encoding="utf-8"
        )
    # the first exam has an example and a theorem, so this theorem is third
    assert "\\setcounter{tcb@cnt@block}{2}" in exam_tex
    # week 1 has one table and one numbered equation
    assert "\\setcounter{tcb@cnt@block}{1}" in week_tex
    assert "\\setcounter{equation}{1}" in week_tex


def test_division_with_custom_xsl(division_project: Path) -> None:
    """A target's own stylesheet still applies when the target builds a
    single division."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "custom", "latex", divisions="exam1", xsl="custom-latex.xsl"
        )
        target.build(generate=False)
        tex = (target.output_dir_abspath() / "exam1.tex").read_text(encoding="utf-8")
    assert "CUSTOM-XSL-MARKER" in tex
    assert "Exam 2" not in tex


def test_division_html_build(division_project: Path) -> None:
    """An HTML target with `divisions` makes one page per division, whatever
    chunking the document would get, with nothing to navigate to and no
    search.  Asked to keep the document's numbers, the division has the
    number it has in the whole book."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "web", "html", divisions="ws-week2", division_numbering="document"
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath() / "ws-week2"
        pages = sorted(p.name for p in out_dir.glob("*.html"))
        page = (out_dir / "course.html").read_text(encoding="utf-8")
        assert not (out_dir / "lunr-pretext-search-index.js").exists()
    # the page is the document root's, and "index.html" leads to it
    assert pages == ["course.html", "index.html"]
    assert "<title>Week 2 Exercises</title>" in page
    assert re.search(r'<span class="codenumber">2\.3</span>', page)
    assert "Week 1 Exercises" not in page
    assert "Weekly Assignments" not in page
    for absent in ("previous-button", "next-button", "up-button", "ptx-search"):
        assert absent not in page


def test_division_html_outward_xref(division_project: Path) -> None:
    """In HTML, a cross-reference leaving the division is its usual text
    with no link, while one that stays inside is still a link."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        exam1 = project.new_target("exam1-web", "html", divisions="exam1")
        exam1.build(generate=False)
        outward = (exam1.output_dir_abspath() / "exam1" / "course.html").read_text(
            encoding="utf-8"
        )
        exam2 = project.new_target("exam2-web", "html", divisions="exam2")
        exam2.build(generate=False)
        inward = (exam2.output_dir_abspath() / "exam2" / "course.html").read_text(
            encoding="utf-8"
        )
    assert "State Theorem\u00a01.1.1." in outward
    assert "thm-key" not in outward
    # numbered afresh by default: Theorem 3.2.1 of the book is the first here
    assert re.search(r'<a [^>]*href="#thm-late"[^>]*>Theorem.1</a>', inward)


def test_division_html_xref_with_several_targets(division_project: Path) -> None:
    """A cross-reference to a list or a range of targets, some or all of
    them outside the division, is its usual text, and not the placeholder
    core writes for a target it cannot find."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target("exam2-web", "html", divisions="exam2")
        target.build(generate=False)
        page = (target.output_dir_abspath() / "exam2" / "course.html").read_text(
            encoding="utf-8"
        )
    assert "missing or not unique" not in page
    assert re.search(r"A list: Theorem.1\.1\.1, Theorem.3\.1\.2\.", page)
    assert re.search(r"A range: Theorem.1\.1\.1\S3\.1\.2\.", page)
    # one target outside the division and one inside it
    assert re.search(r"A mixed list: Theorem.1\.1\.1, Theorem.1\.", page)


def test_division_html_heading_levels(division_project: Path) -> None:
    """The division's heading comes right under the page's: an "h2" below
    the "h1" of the banner, however deep the division is in the document."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        for division in ("ch-exams", "exam2", "ws-week2"):
            target = project.new_target(f"{division}-web", "html", divisions=division)
            target.build(generate=False)
            page = (target.output_dir_abspath() / division / "course.html").read_text(
                encoding="utf-8"
            )
            assert re.findall(r"<(h[1-6]) [^>]*ptx-banner-heading", page) == ["h1"]
            # the first heading to name a kind of thing is the built division's
            first = re.search(
                r'<(h[1-6]) class="heading[^"]*">\s*<span class="type">', page
            )
            assert first is not None and first.group(1) == "h2", division


def test_division_without_title(division_project: Path) -> None:
    """A division with no title of its own gives its page, and its package
    in an LMS, the default title of its kind, never an empty one."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "untitled", "html", compression="scorm", divisions="exam1-exercises"
        )
        target.build(generate=False)
        with zipfile.ZipFile(target.output_dir_abspath() / "exam1-exercises.zip") as zf:
            manifest = zf.read("imsmanifest.xml").decode()
            page = zf.read("course.html").decode()
    assert "<title>Exercises</title>" in manifest
    assert "<title/>" not in manifest
    assert "<title>Exercises</title>" in page


def test_division_scorm_package(division_project: Path) -> None:
    """A target with `divisions` and SCORM compression makes a zip named for the
    division, whose manifest has the division's title and an identifier
    of its own, and which leaves out source maps and compressed twins."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "scorm", "html", compression="scorm", divisions="ws-week2"
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        assert sorted(p.name for p in out_dir.iterdir()) == ["ws-week2.zip"]
        with zipfile.ZipFile(out_dir / "ws-week2.zip") as zf:
            names = zf.namelist()
            manifest = zf.read("imsmanifest.xml").decode()
            page = zf.read("course.html").decode()
    assert "index.html" in names
    assert 'identifier="ptx-course-ws-week2"' in manifest
    assert "<title>Week 2 Exercises</title>" in manifest
    # the script that reports to the LMS is loaded, and shipped
    assert "ptx_scorm_events.js" in page
    assert any(name.endswith("ptx_scorm_events.js") for name in names)
    assert not [name for name in names if name.endswith((".map", ".gz"))]


def test_division_document_name(division_project: Path) -> None:
    """The document's part of a SCORM identifier is its `document-id`, else
    the `xml:id` of its root, else its title as a slug, else the name of
    its source file."""
    source = division_project / "source" / "main.ptx"
    original = source.read_text(encoding="utf-8")

    def name_of(text: str) -> str:
        source.write_text(text)
        with utils.working_directory(division_project):
            target = pr.Project.parse().new_target("t", "html", divisions="exam1")
            return target._document_name()

    with_id = original.replace(
        "<docinfo>", "<docinfo><document-id>my-course</document-id>"
    )
    no_root_id = original.replace('<book xml:id="course">', "<book>")
    no_title = no_root_id.replace("<title>Course Materials</title>", "", 1)
    assert name_of(with_id) == "my-course"
    assert name_of(original) == "course"
    assert name_of(no_root_id) == "course-materials"
    assert name_of(no_title) == "main"


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Skipped since xelatex isn't found.",
)
@pytest.mark.parametrize(
    "source,division",
    [
        ("main.ptx", "ws-week2"),
        ("main.ptx", "exam2"),
        ("article.ptx", "ws-week2"),
        ("article.ptx", "exam2"),
    ],
)
def test_division_pdf_numbers_match(
    division_project: Path, source: str, division: str
) -> None:
    """In the PDF of a division, every number LaTeX produces is the number
    the item has in the whole document.  Core's numbering check compares
    the two for each division and block, and warns in the LaTeX log."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "piece",
            "pdf",
            source=source,
            divisions=division,
            latex_source="yes",
            stringparams={"debug.numbering.check": "yes"},
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        assert (out_dir / f"{division}.pdf").exists()
        latex_log = (out_dir / (Path(source).stem + ".log")).read_text(errors="replace")
    # the check ran...
    assert "ptxnumbercheck" in (out_dir / (Path(source).stem + ".tex")).read_text(
        encoding="utf-8"
    )
    # ...and found nothing
    assert "umber mismatch" not in latex_log


def test_division_numbering_setting() -> None:
    """`division-numbering` says how the divisions of `divisions` are
    numbered, so it needs `divisions`.  Left out, an HTML target numbers
    each division afresh; PDF and LaTeX can only keep the document's
    numbers."""
    project = pr.Project(ptx_version="2")
    assert project.new_target("a", "html", divisions="x")._restart_numbering()
    kept = project.new_target("b", "html", divisions="x", division_numbering="document")
    assert kept.division_numbering == pr.DivisionNumbering.DOCUMENT
    assert not kept._restart_numbering()
    assert not project.new_target("c", "pdf", divisions="x")._restart_numbering()
    with pytest.raises(pydantic.ValidationError, match='has no "divisions"'):
        project.new_target("d", "html", division_numbering="restart")
    with pytest.raises(pydantic.ValidationError, match="only supported for"):
        project.new_target("e", "pdf", divisions="x", division_numbering="restart")
    with pytest.raises(pydantic.ValidationError):
        project.new_target("f", "html", divisions="x", division_numbering="fresh")


def test_division_numbered_afresh(division_project: Path) -> None:
    """Unless told to keep the document's numbers, an HTML division is
    numbered as if it were the whole document: it has no number itself,
    what is inside it counts from 1, and no number begins with the
    division's old number.  A target outside the division keeps its number
    from the whole document."""

    def text_of(page: Path) -> str:
        html = page.read_text(encoding="utf-8")
        body = html[html.index("<section class=") :]
        return " ".join(re.sub(r"<[^>]+>", " ", body).split())

    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "fresh", "html", divisions="ws-week2 exam2 ch-exams"
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        worksheet = text_of(out_dir / "ws-week2" / "course.html")
        section = text_of(out_dir / "exam2" / "course.html")
        chapter = text_of(out_dir / "ch-exams" / "course.html")
    # Worksheet 2.3, with equation (2.3.1) and the second table of its chapter
    assert worksheet.startswith("Worksheet Week 2 Exercises")
    assert "\\tag{1}" in worksheet
    assert "Table 1 . Cubes" in worksheet
    assert "2.3" not in worksheet
    # Section 3.2, with Theorem 3.2.1
    assert section.startswith("Section Exam 2")
    assert "Theorem 1 . A late fact" in section
    # a reference to the theorem, inside, and to others, outside
    assert "Recall Theorem 1 ." in section
    assert "A list: Theorem 1.1.1, Theorem 3.1.2." in section
    assert "A mixed list: Theorem 1.1.1, Theorem 1." in section
    # Chapter 3: its sections are 1 and 2, and blocks are numbered within them
    assert chapter.startswith("Chapter Exams Section 1 Exam 1 Example 1.1")
    assert "Theorem 1.2 . Another fact" in chapter
    assert "Section 2 Exam 2" in chapter
    assert "Theorem 2.1 . A late fact" in chapter
    assert "\\tag{2.1}" in chapter
    assert "3.1" not in chapter and "3.2" not in chapter


# Targets that build divisions of their source: several at once
# ==============================================================


def test_divisions_restrictions() -> None:
    """A target with `divisions` is limited to some formats, cannot be
    standalone, and names its zip of all the outputs with `.zip`."""
    project = pr.Project(ptx_version="2")
    assert project.new_target("a", "pdf", divisions="worksheet").divisions
    with pytest.raises(pydantic.ValidationError):
        project.new_target("b", "epub", divisions="worksheet")
    with pytest.raises(pydantic.ValidationError):
        project.new_target("d", "pdf", divisions="worksheet", standalone="yes")
    # the output-filename names a zip of all the outputs
    with pytest.raises(pydantic.ValidationError, match="must end in"):
        project.new_target(
            "e", "pdf", divisions="worksheet", output_filename="sheets.pdf"
        )


def test_selected_divisions(
    division_project: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Each word of `divisions` is a kind of division, selecting every one
    that has an xml:id, or else the xml:id of one division.  The result is
    in document order, each division once.  A division of a named kind with
    no xml:id is left out, with a warning."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()

        def select(divisions: str) -> List[str]:
            target = project.new_target(
                f"t{len(project.targets)}", "html", divisions=divisions
            )
            return target.selected_divisions()

        assert select("worksheet") == ["ws-week1", "ws-week2"]
        assert "Unlabeled Extras" in caplog.text
        assert select("exam2 exam1") == ["exam1", "exam2"]
        assert select("exam1 worksheet ws-week1") == ["ws-week1", "ws-week2", "exam1"]
        assert select("chapter") == ["ch-background", "ch-weekly", "ch-exams"]
        # a "#" marks an xml:id outright, and is optional
        assert select("#exam2 exam1") == ["exam1", "exam2"]
        # not an xml:id, and not a kind: the message lists the kinds
        with pytest.raises(ValueError, match="no element of the source"):
            select("worksheet no-such-id")
        with pytest.raises(ValueError, match="name the kind: chapter, exercises"):
            select("worksheets")
        # a kind is taken as a kind, so "#" is how to mean an xml:id
        with pytest.raises(ValueError, match="no element of the source"):
            select("#worksheet")
        # a kind the source does not have
        with pytest.raises(ValueError, match='the kind "handout"'):
            select("worksheet handout")
        # the xml:id of something that is not a division
        with pytest.raises(ValueError, match='is a "theorem"'):
            select("thm-key")
        with pytest.raises(ValueError, match="names none"):
            select("  ")
        with pytest.raises(ValueError, match="comma"):
            select("worksheet, exam1")


def test_divisions_latex_build(
    division_project: Path, mocker: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """A target selecting several divisions writes one file per division, named for it, and
    no zip of them all unless asked.  Assets are generated in one pass, not
    once per division.  LaTeX is a draft route, which is said once."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target("sheets", "latex", divisions="worksheet")
        generate_assets = mocker.patch.object(pr.Target, "generate_assets")
        target.build()
        out_dir = target.output_dir_abspath()
        assert sorted(p.name for p in out_dir.glob("*.tex")) == [
            "ws-week1.tex",
            "ws-week2.tex",
        ]
        assert not list(out_dir.glob("*.zip"))
        week1 = (out_dir / "ws-week1.tex").read_text(encoding="utf-8")
    assert generate_assets.call_count == 1
    assert caplog.text.count("experimental draft") == 1
    assert "Week 1 Exercises" in week1
    assert "Week 2 Exercises" not in week1


def test_divisions_scorm_bundle(division_project: Path) -> None:
    """With an output-filename, the SCORM packages of several divisions are also
    gathered into one zip of that name.  Each package inside is complete,
    and has an identifier of its own."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "assignments",
            "html",
            compression="scorm",
            divisions="worksheet #exam1",
            output_filename="assignments.zip",
        )
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        pieces = ["exam1.zip", "ws-week1.zip", "ws-week2.zip"]
        assert sorted(p.name for p in out_dir.iterdir()) == sorted(
            pieces + ["assignments.zip"]
        )
        with zipfile.ZipFile(out_dir / "assignments.zip") as bundle:
            assert sorted(bundle.namelist()) == pieces
            identifiers = set()
            for piece in pieces:
                with zipfile.ZipFile(bundle.open(piece)) as package:
                    assert "course.html" in package.namelist()
                    manifest = package.read("imsmanifest.xml").decode()
                    found = re.search(r'identifier="(ptx-course-[^"]+)"', manifest)
                    assert found is not None
                    identifiers.add(found.group(1))
    assert len(identifiers) == 3


def test_divisions_bundle_name_clash(division_project: Path) -> None:
    """A target whose zip would have the name of one of its divisions'
    outputs is refused, before anything is built."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "clash",
            "html",
            compression="zip",
            divisions="worksheet",
            output_filename="ws-week1.zip",
        )
        with pytest.raises(ValueError, match="both a division and the zip"):
            target.build(generate=False)
        assert not target.output_dir_abspath().exists()


def test_divisions_html_directories(division_project: Path) -> None:
    """Uncompressed HTML is a directory of files, so each division gets a
    directory of its own, named for it, and a page beside them lists them."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target("pages", "html", divisions="#exam1 #exam2")
        target.build(generate=False)
        out_dir = target.output_dir_abspath()
        assert sorted(p.name for p in out_dir.iterdir()) == [
            "exam1",
            "exam2",
            "index.html",
        ]
        exam2 = (out_dir / "exam2" / "course.html").read_text(encoding="utf-8")
        index = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "<title>Exam 2</title>" in exam2
    # the page that `pretext view` opens leads to each division, by title
    assert '<a href="exam1/index.html">Exam 1</a>' in index
    assert '<a href="exam2/index.html">Exam 2</a>' in index
    assert "<h1>Course Materials</h1>" in index


def test_divisions_html_bundle(
    division_project: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Divisions built as uncompressed HTML can be gathered into one zip too,
    holding a directory per division.  HTML is the supported route, so no
    warning of a draft; and a request to build only one `xml:id` is not
    honored, which the build says."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target(
            "pages", "html", divisions="#exam1 #exam2", output_filename="pages.zip"
        )
        target.build(generate=False, xmlid="exam2")
        out_dir = target.output_dir_abspath()
        assert sorted(p.name for p in out_dir.iterdir()) == [
            "exam1",
            "exam2",
            "index.html",
            "pages.zip",
        ]
        with zipfile.ZipFile(out_dir / "pages.zip") as bundle:
            names = bundle.namelist()
    assert "exam1/course.html" in names
    assert "exam2/index.html" in names
    assert 'build only "exam2" is ignored' in caplog.text
    assert "experimental draft" not in caplog.text


@pytest.mark.skipif(
    not HAS_XELATEX,
    reason="Skipped since xelatex isn't found.",
)
def test_divisions_pdf_build(division_project: Path) -> None:
    """A PDF target with several divisions makes one PDF per division."""
    with utils.working_directory(division_project):
        project = pr.Project.parse()
        target = project.new_target("exams", "pdf", divisions="#exam1 #exam2")
        target.build(generate=False)
        assert sorted(p.name for p in target.output_dir_abspath().iterdir()) == [
            "exam1.pdf",
            "exam2.pdf",
        ]
