<?xml version="1.0" encoding="UTF-8"?>
<!-- Number a division afresh, as if it were the whole document.     -->
<!--                                                                 -->
<!-- This file is included by a stylesheet that imports one of the   -->
<!-- "cli-division-*.xsl" conversions, and is applied only when a    -->
<!-- target asks for it.  Without it, a division keeps the numbers   -->
<!-- it has in the whole document, and nothing here is in play.      -->
<!--                                                                 -->
<!-- Core numbers a document in the last two passes of its assembly: -->
<!-- "augment" stamps each division with its level, its own number   -->
<!-- and the number its contents build on, and "serial-stamp" counts -->
<!-- blocks, equations and footnotes.  Both go by where an element   -->
<!-- sits in the tree it is given.  So the same two passes are run   -->
<!-- again, on the pruned tree, where the division is all there is   -->
<!-- to count.                                                       -->
<!--                                                                 -->
<!-- The division, and each of its ancestors, is made to count for   -->
<!-- nothing: it has no number of its own and hands none down.  So a -->
<!-- division within the one built is numbered from 1, and a block   -->
<!-- is "Table 1", or "Theorem 2.1" in the second section of a       -->
<!-- chapter built alone, and never "Table 5.3.1".                   -->
<!--                                                                 -->
<!-- Levels are left as they are in the whole document, so that the  -->
<!-- publication file's numbering levels still decide where counting -->
<!-- starts over.                                                    -->
<xsl:stylesheet version="1.0"
    xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
    xmlns:exsl="http://exslt.org/common"
    xmlns:pi="http://pretextbook.org/2020/pretext/internal"
    extension-element-prefixes="exsl"
    exclude-result-prefixes="pi">

<!-- The numbers stamped on the full document are left behind when  -->
<!-- the division is copied, for the passes below to stamp again.   -->
<!-- A division's level is kept: it is the same in either tree.     -->
<xsl:template match="@pi:serial|@pi:struct|@pi:block-struct" mode="division-copy"/>

<!-- The division and its ancestors: no number, and none handed down -->
<xsl:template match="*[@pi:division = 'ancestor' or @pi:division = 'root']" mode="augment">
    <xsl:copy>
        <xsl:apply-templates select="@*" mode="augment"/>
        <!-- "frontmatter" and "backmatter" carry a level only -->
        <xsl:if test="not(self::frontmatter or self::backmatter)">
            <xsl:attribute name="pi:struct"/>
            <xsl:attribute name="pi:serial"/>
            <xsl:attribute name="pi:block-struct"/>
        </xsl:if>
        <xsl:apply-templates select="node()" mode="augment">
            <xsl:with-param name="parent-struct" select="''"/>
            <xsl:with-param name="level" select="number(@pi:level)"/>
        </xsl:apply-templates>
    </xsl:copy>
</xsl:template>

<!-- The two passes, begun just as core's assembly begins them -->
<xsl:variable name="division-augment-rtf">
    <xsl:apply-templates select="exsl:node-set($division-rtf)" mode="augment"/>
</xsl:variable>

<xsl:variable name="division-restart-rtf">
    <xsl:apply-templates select="exsl:node-set($division-augment-rtf)" mode="serial-stamp">
        <xsl:with-param name="eq-nodes" select="/.."/>
        <xsl:with-param name="fn-nodes" select="/.."/>
        <xsl:with-param name="blocks-nodes" select="/.."/>
        <xsl:with-param name="figure-nodes" select="/.."/>
        <xsl:with-param name="project-nodes" select="/.."/>
        <xsl:with-param name="exercise-nodes" select="/.."/>
        <xsl:with-param name="openproblem-nodes" select="/.."/>
    </xsl:apply-templates>
</xsl:variable>

<!-- Core's input is the tree numbered afresh.  ($docinfo and -->
<!-- $document-root follow, being defined from $root.)        -->
<xsl:variable name="root" select="exsl:node-set($division-restart-rtf)/pretext"/>

<!-- ############################ -->
<!-- The number a block builds on -->
<!-- ############################ -->

<!-- A block's number begins with the number of a division around it, -->
<!-- cut or padded to as many parts as the publication file's level   -->
<!-- for that kind of block.  In the whole document that is counted   -->
<!-- from the top ("5.3" for the third section of chapter five).      -->
<!-- Here the division built is the top, so the parts that would name -->
<!-- it and its ancestors are not wanted, and the count is shortened  -->
<!-- by as many parts as the division's own number had.               -->
<xsl:variable name="division-depth">
    <xsl:variable name="chain" select="string($division-node/@pi:block-struct)"/>
    <xsl:choose>
        <xsl:when test="$chain = ''">
            <xsl:value-of select="0"/>
        </xsl:when>
        <xsl:otherwise>
            <xsl:value-of select="string-length($chain) - string-length(translate($chain, '.', '')) + 1"/>
        </xsl:otherwise>
    </xsl:choose>
</xsl:variable>

<!-- This takes the place of core's template of the same name, in    -->
<!-- "pretext-numbers.xsl", and must follow it: the first part is    -->
<!-- core's, the shortening is the addition.  A block still in the   -->
<!-- full tree (the target of a cross-reference that leaves the      -->
<!-- division) keeps its number from the whole document.             -->
<xsl:template name="block-structure-number">
    <xsl:param name="levels"/>
    <xsl:variable name="raw-struct" select="ancestor::*[@pi:block-struct][1]/@pi:block-struct"/>
    <!-- core: the chain leaves out parts, so one level fewer inside them -->
    <xsl:variable name="effective-levels">
        <xsl:choose>
            <xsl:when test="not($parts = 'absent') and ancestor::*[self::part or self::backmatter]">
                <xsl:choose>
                    <xsl:when test="$levels > 0">
                        <xsl:value-of select="$levels - 1"/>
                    </xsl:when>
                    <xsl:otherwise>
                        <xsl:value-of select="0"/>
                    </xsl:otherwise>
                </xsl:choose>
            </xsl:when>
            <xsl:otherwise>
                <xsl:value-of select="$levels"/>
            </xsl:otherwise>
        </xsl:choose>
    </xsl:variable>
    <!-- the addition -->
    <xsl:variable name="b-in-full-tree" select="generate-id(/) = generate-id($serial-stamp)"/>
    <xsl:variable name="restart-levels">
        <xsl:choose>
            <xsl:when test="$b-in-full-tree">
                <xsl:value-of select="$effective-levels"/>
            </xsl:when>
            <xsl:when test="$effective-levels > $division-depth">
                <xsl:value-of select="$effective-levels - $division-depth"/>
            </xsl:when>
            <xsl:otherwise>
                <xsl:value-of select="0"/>
            </xsl:otherwise>
        </xsl:choose>
    </xsl:variable>
    <xsl:call-template name="truncate-pad-struct">
        <xsl:with-param name="struct" select="$raw-struct"/>
        <xsl:with-param name="levels" select="$restart-levels"/>
    </xsl:call-template>
</xsl:template>

<!-- ################ -->
<!-- Cross-references -->
<!-- ################ -->

<!-- A cross-reference with a target outside the division is given  -->
<!-- its text by core working on the "xref" of the full tree (see    -->
<!-- "cli-division-common.xsl").  Every target is then found in the  -->
<!-- full tree, and a target outside the division rightly shows its  -->
<!-- number in the whole document.  But one of a list may be inside  -->
<!-- the division, and should show the number it has on this page.   -->
<!-- So the text is made for the copy of the "xref" in the division, -->
<!-- with the target taken from the division when it is there.       -->
<xsl:template match="xref[not(@pi:division-xref)]" mode="xref-text">
    <xsl:param name="target"/>
    <xsl:param name="text-style"/>
    <xsl:param name="custom-text" select="''"/>
    <xsl:variable name="origin" select="generate-id(.)"/>
    <xsl:variable name="target-id" select="string($target/@xml:id)"/>
    <xsl:variable name="here" select="$root//*[@xml:id = $target-id]"/>
    <xsl:apply-templates select="$root//xref[@pi:division-origin = $origin]" mode="xref-text">
        <xsl:with-param name="target" select="$here | $target[not($here)]"/>
        <xsl:with-param name="text-style" select="$text-style"/>
        <xsl:with-param name="custom-text" select="$custom-text"/>
    </xsl:apply-templates>
</xsl:template>

</xsl:stylesheet>
