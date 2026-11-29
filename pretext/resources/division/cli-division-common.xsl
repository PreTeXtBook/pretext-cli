<?xml version="1.0" encoding="UTF-8"?>
<!-- Build one division of a document as if it were the whole document. -->
<!--                                                                    -->
<!-- Core's assembly ends with a tree, $serial-stamp, in which every    -->
<!-- numbered element carries its number as attributes (@pi:struct,     -->
<!-- @pi:serial, @pi:level).  The conversions read their input from     -->
<!-- $root, $docinfo and $document-root, which core documents as        -->
<!-- overridable by a conversion.  Here they are overridden with a      -->
<!-- pruned copy of that tree holding only:                             -->
<!--                                                                    -->
<!--   * "docinfo", whole                                               -->
<!--   * the document root, retitled with the division's title          -->
<!--   * each ancestor of the division, as a shell: its attributes, its -->
<!--     title, and the one child leading to the division               -->
<!--   * the division, whole                                            -->
<!--                                                                    -->
<!-- The numbers were stamped on the full document, so the division     -->
<!-- keeps them.  The ancestors stay because core decides much by       -->
<!-- "parent::" and "ancestor::" tests; a format's stylesheet must make -->
<!-- them render as nothing.                                            -->
<!--                                                                    -->
<!-- This file is included, not imported, by a format's stylesheet, so  -->
<!-- its definitions take that stylesheet's precedence over core's.     -->
<xsl:stylesheet version="1.0"
    xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
    xmlns:exsl="http://exslt.org/common"
    xmlns:str="http://exslt.org/strings"
    xmlns:pi="http://pretextbook.org/2020/pretext/internal"
    extension-element-prefixes="exsl str"
    exclude-result-prefixes="pi">

<!-- the @xml:id of the division to build, supplied by the CLI -->
<xsl:param name="cli.division" select="''"/>

<xsl:variable name="division-node" select="$serial-stamp//*[@xml:id = $cli.division]"/>
<!-- the division and its ancestors, for membership tests -->
<xsl:variable name="division-lineage" select="$division-node/ancestor-or-self::*"/>

<xsl:variable name="division-rtf">
    <xsl:if test="not($division-node)">
        <xsl:message terminate="yes">PTX:FATAL:   the division to build ("<xsl:value-of select="$cli.division"/>") is not in the assembled source.  It may belong to a version that this publication file leaves out.  Quitting...</xsl:message>
    </xsl:if>
    <xsl:apply-templates select="$serial-stamp/pretext" mode="division-prune"/>
</xsl:variable>

<!-- the "pretext" element: "docinfo" whole, then on toward the division -->
<xsl:template match="pretext" mode="division-prune">
    <xsl:copy>
        <xsl:copy-of select="@*"/>
        <xsl:copy-of select="docinfo"/>
        <xsl:apply-templates select="*[not(self::docinfo)]" mode="division-prune"/>
    </xsl:copy>
</xsl:template>

<!-- The document root: its title becomes the division's title.  A   -->
<!-- division with no "title" of its own (an "exercises", say) leaves -->
<!-- the root with none, and the root then borrows the division's     -->
<!-- default title: see "Title" below.                                -->
<xsl:template match="pretext/*[not(self::docinfo)]" mode="division-prune">
    <xsl:copy>
        <xsl:attribute name="pi:division">document</xsl:attribute>
        <xsl:copy-of select="@*"/>
        <xsl:copy-of select="$division-node/title"/>
        <xsl:apply-templates select="*[count(.|$division-lineage) = count($division-lineage)]" mode="division-prune"/>
    </xsl:copy>
</xsl:template>

<!-- The division is copied whole.  An ancestor becomes a shell.  A  -->
<!-- match pattern may not use a variable, so one template does both. -->
<xsl:template match="*" mode="division-prune">
    <xsl:choose>
        <xsl:when test="generate-id(.) = generate-id($division-node)">
            <xsl:copy>
                <xsl:attribute name="pi:division">root</xsl:attribute>
                <xsl:apply-templates select="@*|node()" mode="division-copy"/>
            </xsl:copy>
        </xsl:when>
        <xsl:otherwise>
            <xsl:copy>
                <xsl:attribute name="pi:division">ancestor</xsl:attribute>
                <xsl:copy-of select="@*"/>
                <xsl:copy-of select="title"/>
                <xsl:apply-templates select="*[count(.|$division-lineage) = count($division-lineage)]" mode="division-prune"/>
            </xsl:copy>
        </xsl:otherwise>
    </xsl:choose>
</xsl:template>

<!-- Copy the division, marking every cross-reference.  One with a  -->
<!-- target outside the division (its only target, or any one of a  -->
<!-- list, or either end of a range) is "outward", and records which -->
<!-- "xref" of the full tree it came from.  The visible text cannot  -->
<!-- be made here: the templates that make it consult $docinfo,      -->
<!-- which waits on this very tree.                                  -->
<xsl:template match="node()|@*" mode="division-copy">
    <xsl:copy>
        <xsl:apply-templates select="node()|@*" mode="division-copy"/>
    </xsl:copy>
</xsl:template>

<xsl:template match="xref" mode="division-copy">
    <!-- "id()" takes a list separated by spaces, so one call finds -->
    <!-- the targets of a single reference, a list, and a range     -->
    <xsl:variable name="refs" select="normalize-space(translate(concat(@ref, ' ', @first, ' ', @last), ',', ' '))"/>
    <xsl:variable name="targets" select="id($refs)"/>
    <xsl:copy>
        <xsl:choose>
            <!-- If some reference finds no target at all, the "xref" is -->
            <!-- left for core to report, as it would in a full build.   -->
            <xsl:when test="(count($targets) = count(str:tokenize($refs, ' '))) and $targets[not(ancestor-or-self::*[generate-id(.) = generate-id($division-node)])]">
                <xsl:attribute name="pi:division-xref">outward</xsl:attribute>
                <xsl:attribute name="pi:division-origin">
                    <xsl:value-of select="generate-id(.)"/>
                </xsl:attribute>
            </xsl:when>
            <xsl:otherwise>
                <xsl:attribute name="pi:division-xref">inward</xsl:attribute>
            </xsl:otherwise>
        </xsl:choose>
        <xsl:apply-templates select="node()|@*" mode="division-copy"/>
    </xsl:copy>
</xsl:template>

<!-- the overrides of core's input -->
<xsl:variable name="root" select="exsl:node-set($division-rtf)/pretext"/>
<xsl:variable name="docinfo" select="$root/docinfo"/>
<xsl:variable name="document-root" select="$root/*[not(self::docinfo)]"/>

<!-- ################ -->
<!-- Cross-references -->
<!-- ################ -->

<!-- A cross-reference leaving the division gets its usual visible   -->
<!-- text and no link, since there is nothing in this output to link -->
<!-- to.  Core makes the text, from the "xref" as it stands in the   -->
<!-- full tree, where every target can be found.  That covers a      -->
<!-- list or a range as well as a single target.  In a list that     -->
<!-- mixes targets inside and outside the division, none is linked.  -->
<xsl:template match="xref[@pi:division-xref = 'outward']">
    <xsl:variable name="origin" select="@pi:division-origin"/>
    <xsl:apply-templates select="$serial-stamp//xref[generate-id(.) = $origin]"/>
</xsl:template>

<!-- Core first checks that every target of an "xref" exists, and it -->
<!-- looks for them in $root, which is this division only.  An "xref" -->
<!-- with no mark from the copy above is one still in the full tree,  -->
<!-- reached by the template just above, and the copy has checked     -->
<!-- its targets already.  So for it, nothing is wrong.               -->
<xsl:template match="xref[not(@pi:division-xref)]" mode="error-check-xref"/>

<!-- Core hands the finished text to this template to be made into a -->
<!-- link.  For an "xref" still in the full tree, the text is passed -->
<!-- through as it is.                                               -->
<xsl:template match="xref[not(@pi:division-xref)]" mode="xref-link">
    <xsl:param name="content"/>
    <xsl:copy-of select="$content"/>
</xsl:template>

<!-- ##### -->
<!-- Title -->
<!-- ##### -->

<!-- The document root has the division's "title" when there is one. -->
<!-- When there is not, the root has no "title" either, and takes    -->
<!-- the default title of the division ("Exercises", "Worksheet"),   -->
<!-- so that a page, or a package in an LMS, is never nameless.      -->
<xsl:template match="*[@pi:division = 'document']" mode="has-default-title">
    <xsl:text>true</xsl:text>
</xsl:template>

<xsl:template match="*[@pi:division = 'document']" mode="default-title">
    <xsl:apply-templates select="descendant::*[@pi:division = 'root']" mode="default-title"/>
</xsl:template>

</xsl:stylesheet>
