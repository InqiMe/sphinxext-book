Titleqq *slantedtitleqq* ``codetitleqq``
========================================

.. Every word that ends in "qq" has to stand in the PDF and in the ODT. What isn't printed on purpose has no such word:
   comments, entries for an index that a report doesn't have, and text for other builders. Formulas are missing here,
   because one of them stops the build.

.. |swapped| replace:: replacedqq
.. |inline picture| image:: small.png
   :alt: inlinepictureqq
.. |given sign| unicode:: beforesignqq U+00D7 .. a cross
.. role:: customrole
   :class: custom
.. role:: python(code)
   :language: python

Leadqq.

Roles
-----

Text |swapped| and |given sign| and |inline picture| and *italicqq*, **strongqq**, ``literalqq  twospacesqq``, :sub:`subscriptqq`, :sup:`highqq`,
:emphasis:`emphasisqq`, :strong:`strongroleqq`, :literal:`literalroleqq`, :title-reference:`referenceqq`, :code:`coderoleqq`,
:python:`colouredqq = None`, :customrole:`customroleqq`, :kbd:`Ctrl+Keyqq`, :command:`commandqq`, :dfn:`definedqq`, :file:`/usr/{variableqq}/fileqq`,
:samp:`print({sampleqq})`, :guilabel:`&Buttonqq`, :menuselection:`Menuqq --> Entryqq`, :mimetype:`text/mimeqq`, :program:`programqq`,
:option:`switchlinkqq <programqq --switchqq>`, :envvar:`VARIABLEqq`, :pep:`pepqq <8>`, :rfc:`rfcqq <1149>`, :cve:`cveqq <2020-10735>`, :cwe:`cweqq <787>`,
:abbr:`ABBRqq (thelongformqq ofitqq)`, :manpage:`manualqq(1)`, :newsgroup:`newsqq`, :makevar:`makeqq`, :regexp:`patternqq`, :token:`grammarqq`,
:keyword:`keywordqq`, :download:`downloadqq <table.csv>`, :term:`Firsttermqq`, :term:`shownqq <Lastqq term>`, :ref:`anchoredqq <target>`,
:numref:`Listingqq %s <named listing>`, :doc:`documentqq <second>`, :any:`anyqq <target>`, :py:func:`functionlinkqq <measure>`, [Citationqq]_, [#named]_,
[#]_, [*]_, `anonymousqq <https://example.org/a>`__, `namedlinkqq <https://example.org/b>`_, https://example.org/addressqq and mailqq@example.org.

Blocks of text
--------------

.. epigraph::

   Epigraphqq.

   -- Attributionqq

.. highlights::

   Highlightsqq.

.. pull-quote::

   Pulledqq.

.. compound::

   Compoundbeginqq ::

      compoundcodeqq

   Compoundendqq.

.. container:: custom

   Containedqq.

.. class:: custom

Classedqq.

.. centered:: Centeredqq

.. rubric:: Rubricqq

.. sidebar:: Sidebarqq
   :subtitle: Undertitleqq

   Besideqq.

.. topic:: Topicqq

   Topicwordsqq.

.. hlist::
   :columns: 3

   * Acrossoneqq
   * Acrosstwoqq
   * Acrossthreeqq

.. acks::

   * Thankedoneqq
   * Thankedtwoqq

.. include:: included.txt

.. only:: html

   Onlyhtmlqq.

.. only:: latex

   Nobody prints this.

| Verseoneqq
|    Versetwoqq
|
| Versethreeqq

   Quotedqq.

   Quotedagainqq.

      Quoteddeepqq.

----

Behindruleqq.

Boxes
-----

.. attention:: Attentionqq
.. caution:: Cautionqq
.. danger:: Dangerqq
.. error:: Errorqq
.. hint:: Hintqq
.. important:: Importantqq
.. note:: Noteqq
.. tip:: Tipqq
.. warning:: Warningqq
.. admonition:: Ownboxqq

   Ownwordsqq.

   .. note:: Innernoteqq

.. note::
   :collapsible: closed

   Collapsedqq.

   * Boxeditemqq

   +-----------+-----------+
   | Boxcellqq | Boxsideqq |
   +-----------+-----------+

.. seealso:: Seeshortqq

.. seealso::

   Seetermqq
      Seeexplainedqq

.. versionadded:: 1.0 Addedqq
.. versionchanged:: 1.1 Changedqq

   Changedbelowqq.

.. deprecated:: 1.2 Deprecatedqq
.. versionremoved:: 1.3 Removedqq

Pictures and tables
-------------------

.. figure:: small.png
   :alt: figurepictureqq
   :figwidth: 60%
   :align: right

   Figurecaptionqq.

   Legendqq.

   +----------+----------+
   | Legendaqq| Legendbqq|
   +----------+----------+

.. figure:: small.png
   :alt: uncaptionedqq

.. image:: small.png
   :alt: linkedpictureqq
   :target: https://example.org/picture
   :align: center
   :scale: 200

.. table:: Tablecaptionqq
   :widths: 20 80
   :align: right

   ========== ===========
   Simpleaqq  Simplebqq
   ========== ===========
   Simplecqq  Simpledqq

              Simpleeqq
   Simplefqq  - Celllistqq
   ---------- -----------
   Spannedqq
   ======================

.. csv-table:: Csvcaptionqq
   :header: "Csvheadqq", "Csvheadtwoqq"
   :stub-columns: 1
   :file: table.csv

.. list-table:: Listcaptionqq
   :header-rows: 1

   * - Listheadqq
     - Listheadtwoqq
   * - .. image:: small.png
          :alt: cellpictureqq
     - .. note:: Cellnoteqq
   * - .. code-block:: python

          cellcodeqq = 1
     - | Cellverseqq
       | Cellversetwoqq

+-----------+-----------+
| Gridaqq   | Gridbqq   |
| Gridcqq   +-----------+
|           | Griddqq   |
+===========+===========+
| Grideqq   | - Gridfqq |
+-----------+-----------+

Code
----

.. code-block:: python
   :caption: Codecaptionqq
   :name: named listing
   :linenos:
   :lineno-start: 97
   :emphasize-lines: 2

   def long_nameqq(first="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", second="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", thirdqq=3):
       """Docstringqq."""

.. literalinclude:: example.py
   :caption: Includedcaptionqq
   :pyobject: Example
   :lineno-match:

.. literalinclude:: example.py
   :diff: older.py

.. parsed-literal::

   parsedqq *parsedslantedqq* |swapped| `parsedlinkqq <https://example.org/c>`_

.. code-block:: console

   $ consoleqq --consoleoptionqq

.. code:: python

   docutilscodeqq = 1

.. highlight:: none

::

   blockqq

>>> doctestqq = 1
>>> doctestqq
1

.. productionlist::
   grammarqq: `othertokenqq` | "quotedtokenqq"
   othertokenqq: "endtokenqq"

The reference
-------------

.. program:: programqq

.. option:: --switchqq <argumentqq>, -o

   Optionwordsqq.

.. envvar:: VARIABLEqq

   Variablewordsqq.

.. confval:: settingqq
   :type: settingtypeqq
   :default: settingdefaultqq

   Settingwordsqq.

.. describe:: describedqq

   Describedwordsqq.

.. py:module:: moduleqq
   :synopsis: No page of a website prints this.

.. py:function:: measure(roomqq, *, unitqq="mm") -> resultqq
   :module:

   Measurewordsqq.

   :param roomqq: Paramqq.
   :type roomqq: paramtypeqq
   :param unitqq: Paramtwoqq.
   :returns: Returnsqq.
   :rtype: returntypeqq
   :raises Faultqq: Raisesqq.
   :var stateqq: Varqq.

.. py:decorator:: decoratorqq

.. py:class:: Classqq(parentqq)
   :final:

   Classwordsqq.

   .. py:method:: methodqq()
      :abstractmethod:

      Methodwordsqq.

   .. py:property:: propertyqq
      :type: propertytypeqq

   .. py:attribute:: attributeqq
      :value: "attributevalueqq"

.. py:exception:: Exceptionqq

.. py:data:: dataqq

.. c:function:: int cfunctionqq(char *cparameterqq)

   Cwordsqq.

.. c:macro:: MACROqq

.. cpp:class:: cppclassqq : public cppbaseqq

   Cppwordsqq.

.. js:function:: jsfunctionqq(jsparameterqq)

   Jswordsqq.

.. rst:directive:: directiveqq

   Directivewordsqq.

.. rst:role:: newroleqq

Lists
-----

#. Countedqq
#. Countedtwoqq

   a. Letterqq
   b. Lettertwoqq

      i. Romanqq
      ii. Romantwoqq

   A) Capitalqq

* Bulletqq

  Bulletbelowqq

  .. figure:: small.png
     :alt: listpictureqq

     Listpicturecaptionqq

  * Bulletdeepqq

    ============ ============
    Listtableqq  Listtabletwoqq
    ============ ============

-a                shortoptionqq
-b VALUEqq        valueoptionqq
--long=FILEqq     longoptionqq

:Fieldqq: Fieldvalueqq
:Otherfieldqq: Fieldparagraphqq.

   Fieldsecondqq.

Termqq : Classifierqq
   Definitionqq.

   Definitiontwoqq.

Termlistqq
   * Definitionlistqq

      Definitionquoteqq

.. glossary::
   :sorted:

   Firsttermqq
   Synonymqq
      Glossaryqq.

      Glossarytwoqq.

   Lastqq term
      .. image:: small.png
         :alt: glossarypictureqq

.. index:: pair: hidden; entry

.. _target:

Notes
-----

.. [Citationqq] Citedqq.
.. [#named] Footnoteqq.

   Footnotetwoqq.

   .. code-block:: python

      footnotecodeqq = 1

.. [#] Autonoteqq.
.. [*] Symbolnoteqq.

.. toctree::

   second
