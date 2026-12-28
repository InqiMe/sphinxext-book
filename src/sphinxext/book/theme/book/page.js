/* Finish the page once its fonts and pictures are there, and tell the build what can't be printed as it is. The build
   reads that from an attribute of the root element. On a screen the page is as wide as the text area on paper, so its
   lines break in the same places. */
// The fonts are asked for by name. "ready" alone is true too early, while no font has begun to load. A drawing may ask
// for one that can't be had, and it is printed without it. The pictures are there when the window has loaded. To ask each
// one to be decoded would be wrong, because the browser's virtual clock doesn't wait for that. On a busy machine such a
// page was printed before this script had run.
var ours = document.currentScript;
Promise.allSettled([
  ...Array.from(document.fonts, function (font) { return font.load(); }),
  new Promise(function (loaded) { window.addEventListener("load", loaded); })
]).then(function () {
  var body = document.body;
  var style = getComputedStyle(document.documentElement);
  var millimetre = 96 / 25.4;
  function measure(name) { return parseFloat(style.getPropertyValue(name)) * millimetre; }
  var widest = measure("--block"), outset = measure("--outset"), page = measure("--page");

  /* A closed box can't be opened on paper, so its words have to stand there. */
  document.querySelectorAll("details").forEach(function (box) { box.open = true; });
  /* A blank page before a part of a bound book, where the build found that one is needed. */
  var blanks = JSON.parse(body.getAttribute("data-blank") || "{}");
  Object.keys(blanks).forEach(function (name) {
    var part = document.getElementById(name).closest("section, footer");
    for (var count = 0; count < blanks[name]; count += 1) {
      var empty = document.createElement("div");
      empty.className = "empty";
      part.before(empty);
    }
  });
  /* What stands on a left page of a bound book hangs out to the left. */
  JSON.parse(body.getAttribute("data-left") || "[]").forEach(function (name) {
    document.getElementById(name).closest(".term-note, .wide").classList.add("on-left");
  });
  /* The address of a chapter stands in full only where it fits on one line. Otherwise words lead to it on a screen. */
  document.querySelectorAll("p.online").forEach(function (line) {
    var address = line.firstElementChild;
    if (address.getBoundingClientRect().width > widest) { address.textContent = address.getAttribute("data-words"); }
  });
  /* A formula in running text that would break gets a line of its own, with the mark that follows it. */
  document.querySelectorAll("div.text > p > code").forEach(function (code) {
    if (code.getClientRects().length < 2 || code.textContent.length < 40 || code.textContent.indexOf(" ") < 0) { return; }
    var line = document.createElement("span"), next = code.nextSibling;
    line.className = "formula";
    code.before(line);
    line.append(code);
    // A longer one breaks within its sentence. Beyond the margin it would be cut off, or all pages would shrink for it.
    if (code.getBoundingClientRect().right > line.parentElement.getBoundingClientRect().right + 1) { line.replaceWith(code); return; }
    var mark = next && next.nodeType === Node.TEXT_NODE && /^[.,;:]\s*/.exec(next.data);
    if (mark) { line.append(mark[0].trim()); next.data = next.data.slice(mark[0].length); }
  });

  /* A paragraph's last two words stay together, so that none ends in a single word. */
  document.querySelectorAll("div.text p").forEach(function (paragraph) {
    var last = paragraph.lastChild;
    while (last && last.nodeType === Node.ELEMENT_NODE && last.matches("span")) { last = last.lastChild; }
    var found = last && last.nodeType === Node.TEXT_NODE && /\S+\s+\S+\s*$/.exec(last.data);
    if (!found || found[0].length > 24 || found.index === 0) { return; }
    var words = document.createElement("span");
    words.className = "last-words";
    words.textContent = found[0];
    last.data = last.data.slice(0, found.index);
    last.after(words);
  });

  /* A mark of the index stands in front of what it marks. Left there it would stay at the foot of a page when that goes to
     the next one, and much of what can stand between them prints nothing. So the names of a mark go onto the first word or
     picture that is printed behind it. Behind the last one of its chapter it means the one before it. The document's title is
     printed by itself, in a header of its own. */
  var seen = { visibilityProperty: true, opacityProperty: true };
  function printed(mark, chapter) {
    var walk = document.createTreeWalker(chapter || body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, function (node) {
      if (node.nodeType === Node.ELEMENT_NODE) {
        // A note in the margin stands before its block, and the mark means the block. The number of a heading or a caption stands
        // before its words, and LibreOffice counts it anew, so an ODT couldn't hold a name there.
        if (node.matches(".term-note, .section-number, .caption-number") && !node.contains(mark)) { return NodeFilter.FILTER_REJECT; }
        return node.matches("img, svg") && node.checkVisibility(seen) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      }
      return /\S/.test(node.data) && node.parentElement.checkVisibility(seen) && !node.parentElement.closest("svg") ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
    });
    walk.currentNode = mark;
    return chapter ? walk.nextNode() : walk.previousNode();
  }
  var marks = Array.from(document.querySelectorAll("template[data-marks]")), letters = new Intl.Segmenter();
  // What stands behind the names of a word, and the outermost name around a picture, by the word's node and the picture.
  var behind = new Map();
  // All of them are looked for first, since each name changes the nodes among which the next one is looked for.
  var things = marks.map(function (mark) { return printed(mark, mark.closest("section, header")) || printed(mark); });
  marks.forEach(function (mark, index) {
    var thing = things[index];
    JSON.parse(mark.getAttribute("data-marks")).forEach(function (name) {
      var place = document.createElement("span");
      place.id = name;
      if (thing.nodeType === Node.TEXT_NODE) {
        if (!behind.has(thing)) {
          // Before a word the name could stay at the end of the line above. Around it the name would begin with the box of its
          // letters, and that of a raised word or of a large title begins above its line. At the head of a page both are another
          // page. So the name stands behind the first letter. An ODT has no pages yet, and a name parts no word there.
          var start = thing.data.search(/\S/), first = letters.segment(thing.data.slice(start))[Symbol.iterator]().next().value.segment;
          behind.set(thing, thing.splitText(start + (body.hasAttribute("data-odt") ? 0 : first.length)));
        }
        place.style.cssText = "font-size: 1px; line-height: 0";
        behind.get(thing).before(place);
        return;
      }
      // The stylesheet knows a picture by the block that holds it, so it keeps what it got there.
      var picture = behind.get(thing) || thing;
      place.style.display = thing.style.display = getComputedStyle(thing).display;
      picture.before(place);
      place.append(picture);
      behind.set(thing, place);
    });
    mark.remove();
  });

  /* A picture that would leave a gap waits until the given number of blocks of its section have gone first. */
  var later = JSON.parse(body.getAttribute("data-later") || "{}");
  Object.keys(later).forEach(function (name) {
    // Sphinx may put the name on an empty element inside the picture's block.
    var picture = document.getElementById(name).closest("div.figure");
    for (var step = 0; step < later[name]; step += 1) {
      var next = picture.nextElementSibling;
      while (next && next.matches(".term-note")) { next = next.nextElementSibling; }
      // A numbered picture or table keeps its order, and a heading its section.
      if (!next || next.matches("h1, h2, h3, h4, h5, h6, .figure, .table-holder, table")) { break; }
      next.after(picture);
    }
  });

  /* A note that would stand on another page than its block begins a new page with it, and with the heading above them. */
  JSON.parse(body.getAttribute("data-breaks") || "[]").forEach(function (name) {
    var first = document.getElementById(name).closest(".term-note"), other = first.previousElementSibling;
    while (other && other.matches(".term-note, h2, h3, h4, h5, h6")) { first = other; other = first.previousElementSibling; }
    var end = document.createElement("div");
    end.className = "page-break";
    first.before(end);
    if (!first.matches(".term-note")) { first.style.marginBlockStart = 0; }
  });

  /* A short name in code never breaks. A long one may break after a stroke, a dot or an underscore, so that a line
     beside it need not be loose. */
  function letBreak(element, places) {
    var walk = document.createTreeWalker(element, NodeFilter.SHOW_TEXT), found = [];
    while (walk.nextNode()) { found.push(walk.currentNode); }
    found.forEach(function (node) {
      // A listing in a cell keeps its lines.
      if (node.parentElement.closest("pre")) { return; }
      var fragment = document.createDocumentFragment();
      node.data.split(places).forEach(function (piece, index) {
        if (index) { fragment.append(document.createElement("wbr")); }
        fragment.append(piece);
      });
      node.replaceWith(fragment);
    });
  }
  document.querySelectorAll("p code, li code, dd code").forEach(function (code) {
    if (code.closest("th, td")) { return; }
    if (code.textContent.length < 13) { code.style.whiteSpace = "nowrap"; return; }
    letBreak(code, /(?<=[\/_.])(?=\w)/);
  });

  /* Each line of folded code gets a block of its own, and a mark before every row but its first one. Without it a reader
     would take a fold for the end of a line. A piece of coloured code can reach over several lines, and a range parts it
     and keeps its colour. */
  document.querySelectorAll(".folded pre").forEach(function (code) {
    var walk = document.createTreeWalker(code, NodeFilter.SHOW_TEXT), ends = [], lines = [];
    while (walk.nextNode()) {
      for (var at = walk.currentNode.data.indexOf("\n"); at >= 0; at = walk.currentNode.data.indexOf("\n", at + 1)) {
        ends.push([walk.currentNode, at + 1]);
      }
    }
    function cut(node, offset) {
      var range = document.createRange(), line = document.createElement("span");
      range.setStart(node, offset);
      range.setEnd(code, code.childNodes.length);
      line.className = "code-line";
      line.append(range.extractContents());
      if (line.textContent) { lines.unshift(line); }
    }
    // From the last line to the first, so that the places before it stay true.
    ends.reverse().forEach(function (end) { cut(end[0], end[1]); });
    cut(code, 0);
    code.replaceChildren(...lines);
    var height = parseFloat(getComputedStyle(code).lineHeight);
    lines.map(function (line) { return Math.round(line.getBoundingClientRect().height / height); }).forEach(function (rows, index) {
      for (var row = 1; row < rows; row += 1) {
        var mark = document.createElement("span");
        mark.className = "goes-on";
        mark.style.top = row * height + "px";
        lines[index].append(mark);
      }
    });
  });

  /* How wide a block is, and how wide its place. */
  function needs(block) {
    // A block that goes on in the next column has a rectangle in each.
    return Math.max(block.scrollWidth || 0, ...Array.from(block.getClientRects(), function (part) { return part.width; }));
  }
  function room(block) {
    if (block.closest(".outset")) { return outset; }
    if (block.closest(".wide")) { return widest; }
    var holder = block.parentElement;
    // A tag of raw HTML that nobody closes, such as <name>, lies around all that follows and has no width of its own.
    while (getComputedStyle(holder).display === "inline") { holder = holder.parentElement; }
    var around = getComputedStyle(holder);
    return holder.clientWidth - parseFloat(around.paddingInlineStart) - parseFloat(around.paddingInlineEnd);
  }
  function isTooWide(block) { return needs(block) > room(block) + 1; }

  /* A cell's code and its longest values stand in one line each. Where a table is too wide for that, they break behind
     their signs. A number never does, also where it has a unit behind it: "1,234" above "567" reads as two numbers. */
  var behindSign = /(?<=[\/_.,:;=|&+()\[\]{}<>-])(?<!\d[.,](?=\d))(?=[^\s\/_.,:;=|&+()\[\]{}<>-])/;
  document.querySelectorAll("table").forEach(function (table) {
    if (!isTooWide(table)) { return; }
    table.classList.add("breaking");
    table.querySelectorAll("th, td:not(.number)").forEach(function (cell) { letBreak(cell, behindSign); });
    // The browser shares the width by what the columns hold, so the names break as seldom as they can. A table that is
    // still too wide keeps its columns as narrow as they get.
    var tight = table.classList.contains("tight");
    table.classList.remove("tight");
    if (tight && isTooWide(table)) { table.classList.add("tight"); }
  });

  /* The space between two columns of a table of many columns is the same everywhere. Left alone, the browser gives more
     of it to the columns with wide heads, and long numbers stand close together elsewhere. */
  document.querySelectorAll("table.tight").forEach(function (table) {
    var whole = table.getBoundingClientRect().width;
    var heads = Array.from((table.tHead ? table.tHead.rows[0] : table.querySelector("tbody > tr:not(.group)")).cells);
    table.classList.add("measured");
    var least = heads.map(function (head) { return head.getBoundingClientRect().width; });
    table.classList.remove("measured");
    var gap = (whole - least.reduce(function (sum, width) { return sum + width; }, 0)) / (heads.length - 1);
    if (gap <= 0) { return; }
    table.classList.add("even");
    table.style.setProperty("--between", gap + "px");
    heads.forEach(function (head, index) { head.style.width = least[index] + (index < heads.length - 1 ? gap : 0) + "px"; });
  });

  /* A heading keeps at least three lines of its text. A paragraph too short for that keeps what follows it, and one of
     up to four lines, which cannot be divided with three lines above and two below, stays whole. A list counts by its
     items. What ends its section keeps nothing, because the next heading is not its text. */
  function lineCount(block) {
    var height = Array.from(block.getClientRects()).reduce(function (sum, part) { return sum + part.height; }, 0);
    return Math.round(height / parseFloat(getComputedStyle(block).lineHeight));
  }
  function endsSection(block) {
    var next = block.nextElementSibling;
    while (next && next.matches(".term-note")) { next = next.nextElementSibling; }
    return !next || next.matches("h1, h2, h3, h4, h5, h6");
  }
  document.querySelectorAll("h2, h3, h4, h5, h6").forEach(function (heading) {
    var kept = 0;
    for (var next = heading.nextElementSibling; next && kept < 3; next = next.nextElementSibling) {
      if (next.matches(".term-note")) { continue; }
      if (!next.matches("p, ul, ol")) { break; }
      var parts = Array.from(next.matches("p") ? [next] : next.children), ends = endsSection(next);
      parts.forEach(function (part, index) {
        if (kept >= 3) { return; }
        var lines = lineCount(part);
        part.style.orphans = 3;
        if (lines < 5) { part.style.breakInside = "avoid"; }
        kept += lines;
        if (kept < 3 && !(ends && index === parts.length - 1)) { part.style.breakAfter = "avoid"; }
      });
      if (kept < 3 && !ends) { next.style.breakAfter = "avoid"; }
    }
  });

  /* Code is never divided where it fits a page, and the sentence before it stands with it where both have room. A longer
     listing breaks, but its first lines stand with the sentence. */
  function before(block) {
    var other = block.previousElementSibling;
    while (other && other.matches(".term-note")) { other = other.previousElementSibling; }
    return other;
  }
  var listings = "div.cell, div.literal-block-wrapper, div[class*='highlight-'], pre.literal-block";
  document.querySelectorAll(listings).forEach(function (listing) {
    var box = listing.getBoundingClientRect(), whole = box.height <= page;
    if (!listing.matches("div.cell")) {
      if (whole) { listing.style.breakInside = "avoid"; }
    } else if (!whole) {
      // Its code stays in one piece, so what the code printed may begin on the next page.
      listing.querySelectorAll("div.cell_output").forEach(function (output) { output.style.breakBefore = "auto"; });
    }
    if (listing.parentElement.closest(listings)) { return; }
    var sentence = before(listing), bottom = whole ? box.bottom : box.top + 3 * parseFloat(getComputedStyle(listing).lineHeight);
    if (!sentence) { return; }
    var above = sentence.getBoundingClientRect(), start = above.top;
    if (sentence.matches("p")) {
      if (lineCount(sentence) > 3 && sentence.style.breakInside !== "avoid") {
        // The browser parts such a paragraph, and its last two lines go with the code.
        start = above.bottom - 2 * parseFloat(getComputedStyle(sentence).lineHeight);
      } else if (before(sentence) && before(sentence).matches("h1, h2, h3, h4, h5, h6")) {
        start = before(sentence).getBoundingClientRect().top;
      }
    } else if (!sentence.matches("h1, h2, h3, h4, h5, h6")) {
      return;
    }
    sentence.style.breakAfter = bottom - start <= page ? "avoid" : "auto";
  });

  /* What can't be printed as it is, for the build: blocks that are too wide, pictures that don't show, and signs that no
     typeface has. */
  function whereOf(element) {
    var source = element.closest("[data-source]");
    return source ? source.getAttribute("data-source") : "the pages";
  }
  var report = { wide: [], pictures: [], signs: [] }, wide = [];
  function addWide(block, needed, there) {
    wide.push(block);
    report.wide.push({
      where: whereOf(block), source: block.textContent.trim().split("\n")[0], element: block.tagName.toLowerCase(),
      needs: Math.ceil(needed / millimetre), has: Math.floor(there / millimetre)
    });
  }
  document.querySelectorAll("pre, table, div.figure, svg.drawing, img, dt.sig, p, h1, h2, h3, h4, h5, h6").forEach(function (block) {
    var holder = block.closest("td, th");
    if ((holder && !block.matches("table")) || block.closest(".cover-picture") || !isTooWide(block)) { return; }
    if (wide.some(function (other) { return other.contains(block); })) { return; }
    // Where a picture makes its block too wide, the message is about the picture.
    var place = room(block), picture = Array.from(block.querySelectorAll("img, svg")).find(function (inner) {
      return inner.getBoundingClientRect().width > place + 1;
    });
    if (picture && !block.matches("table")) { addWide(picture, picture.getBoundingClientRect().width, place); }
    else { addWide(block, needs(block), place); }
  });
  /* Whatever else reaches beyond the area that the browser lays out, which ends where the widest tables end. It would be
     cut off there, or all pages would get smaller for it. */
  var edge = body.getBoundingClientRect().left - measure("--table-start") + outset + 1, range = document.createRange();
  var walk = document.createTreeWalker(body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    var node = walk.currentNode, block = node.nodeType === Node.TEXT_NODE ? node.parentElement : node;
    range.selectNodeContents(node);
    var box = (node === block ? node : range).getBoundingClientRect();
    if (box.right <= edge) { continue; }
    // The covers have edges of their own, and a drawing doesn't show what lies outside of it. What stands in one line
    // with others is measured by its text.
    if (block.closest(".title-page, .back-cover") || block.parentElement.closest("svg")) { continue; }
    if (node === block && getComputedStyle(block).display === "inline" && !block.matches("img, svg")) { continue; }
    if (wide.some(function (other) { return other.contains(block) || block.contains(other); })) { continue; }
    addWide(block, box.width, edge - box.left);
  }
  Array.from(document.images).forEach(function (picture) {
    // Without an address it is a name in angle brackets.
    var address = picture.getAttribute("src");
    if (address && !picture.naturalWidth) { report.pictures.push({ where: whereOf(picture), source: address }); }
  });
  /* A link to another file leads nowhere for a reader, and the PDF would hold the whole path of this machine to it. So its
     words stay without a link. */
  var drawn = "http://www.w3.org/1999/xlink";
  function addressOf(element) { return (element.getAttribute("href") || element.getAttributeNS(drawn, "href") || "").trim(); }
  report.links = Array.from(document.querySelectorAll("a")).filter(function (link) {
    var address = addressOf(link);
    return address && !address.startsWith("#") && (URL.parse(address, document.baseURI) || {}).protocol === "file:";
  }).map(function (link) {
    var found = { where: whereOf(link), words: link.textContent.trim().replace(/\s+/g, " "), address: addressOf(link) };
    link.removeAttribute("href");
    link.removeAttributeNS(drawn, "href");
    return found;
  });
  /* What prints as nothing or as an empty box. A drawing's script changes nothing, and its pictures were looked at as
     its file was read. */
  report.elements = Array.from(document.querySelectorAll("iframe, object, embed, video, audio, canvas, script, image, feImage, use")).filter(function (element) {
    var drawing = element.closest(".drawing, .cover-picture"), address = addressOf(element);
    if (element.matches("script")) { return element !== ours && !drawing; }
    return !element.matches("image, feImage, use") || (!drawing && address && !/^(#|data:)/.test(address));
  }).map(function (element) {
    return {
      where: whereOf(element), tag: element.localName, graphviz: Boolean(element.closest(".graphviz")),
      address: element.matches("image, feImage, use") ? addressOf(element) : ""
    };
  });
  /* The names of tags that mean nothing in HTML. */
  report.unknown = JSON.parse(body.getAttribute("data-tags") || "[]").filter(function (name) {
    try {
      var element = document.createElement(name);
      return element instanceof HTMLUnknownElement || !element.matches(":defined");
    } catch (error) { return true; }
  });
  /* The places that the index names and the page doesn't hold, since an extension can leave out a node. */
  report.lost = JSON.parse(body.getAttribute("data-places") || "[]").filter(function (name) { return !document.getElementById(name); });
  /* A sign that no typeface has looks like every other such sign. The last number but one of all can never get a sign. */
  function draw(sign) {
    var canvas = document.createElement("canvas"), context = canvas.getContext("2d");
    canvas.width = canvas.height = 60;
    context.font = "30px " + getComputedStyle(body).fontFamily;
    context.fillText(sign, 5, 45);
    return canvas.toDataURL();
  }
  var nothing = draw("\u{10fffe}");
  report.signs = JSON.parse(body.getAttribute("data-signs") || "[]").filter(function (sign) { return draw(sign) === nothing; });
  document.documentElement.setAttribute("data-report", JSON.stringify(report));
  if (body.hasAttribute("data-odt")) {
    // Nobody sees what the ODT would lose or what fails here, so the build has to say it. The place is read at once, since an
    // element can leave the page afterwards.
    var faults = [];
    try { prepareForOdt(function (element, message) { faults.push({ where: whereOf(element), message: message }); }); }
    catch (error) {
      var block = (error.element || body).closest("[data-source]");
      faults.push({ where: whereOf(error.element || body), error: String(error), raw: Boolean(block && (block.matches("[data-raw]") || block.querySelector("[data-raw]"))) });
    }
    if (faults.length) { document.documentElement.setAttribute("data-odt-faults", JSON.stringify(faults)); }
  }
  /* The build looks for this mark in the title of each PDF. Where it is left, the browser has printed too early. So it
     goes last. */
  document.title = document.title.slice(0, -body.getAttribute("data-unfinished").length);
});
