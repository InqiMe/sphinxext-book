/* Turn the finished page into one from which the writer of the ODT can take everything as the browser laid it out: only
   what a reader sees, with the places and sizes of the blocks, and each drawing as a picture that needs no stylesheet.
   The build reads that page and never prints it. Lengths are in millimetres, and places and heights of blocks in points.
   `tell` takes an element and a message about it, which stops the ODT. */
function prepareForOdt(tell) {
  var body = document.body, millimetre = 96 / 25.4, point = 96 / 72;
  function toMillimetres(pixels) { return (pixels / millimetre).toFixed(2); }
  function toPoints(pixels) { return (pixels / point).toFixed(2); }
  function isInDrawing(element) { return element.parentElement && element.parentElement.closest("svg"); }
  /* Do something with each element that a selector finds. An error takes the element along, so the build can name its line. */
  function each(selector, act) {
    document.querySelectorAll(selector).forEach(function (element) {
      try { act(element); } catch (error) { error.element = error.element || element; throw error; }
    });
  }

  // What stands in one of these names is measured below. Raw HTML can have them too, and there they mean nothing.
  var measured = ["block", "column", "columns", "direction", "down", "first", "gap", "height", "keep", "marker", "note", "rows", "sign", "top", "width"];
  each("body, body *", function (element) {
    if (isInDrawing(element)) { return; }
    measured.forEach(function (name) { element.removeAttribute("data-" + name); });
    var style = getComputedStyle(element);
    // The build has warned that nobody reads what stands in the second kind of elements.
    if (style.display === "none" || element.matches("select, textarea, noembed, noframes, xmp")) {
      // The rules of the page count until everything is read.
      if (!element.matches("style")) { element.remove(); }
      return;
    }
    if (element.matches("ul, ol")) {
      // A sign that the page has chosen itself stands in quotation marks.
      var sign = /^(["'])(.*)\1$/s.exec(style.listStyleType);
      element.setAttribute(sign ? "data-sign" : "data-marker", sign ? sign[2].replace(/\\(.)/g, "$1") : style.listStyleType);
    }
    if (style.direction !== getComputedStyle(element.parentElement).direction) { element.setAttribute("data-direction", style.direction); }
    if (style.display.startsWith("inline") || element.matches("tr, td, th")) { return; }
    var box = element.getBoundingClientRect();
    element.setAttribute("data-top", toPoints(box.top));
    element.setAttribute("data-height", toPoints(box.height));
    // The block stays on one page with the next one.
    if (style.breakAfter === "avoid") { element.setAttribute("data-keep", ""); }
    // A paragraph below a heading keeps three of its lines there, and a short one all of them.
    if (element.matches("p") && style.orphans === "3") { element.setAttribute("data-first", style.breakInside === "avoid" ? "whole" : "three"); }
  });
  /* A name in angle brackets is no tag of HTML. Its words stay, as they do on paper. */
  each("body *", function (element) {
    if (element.closest("svg")) { return; }
    if (element instanceof HTMLUnknownElement || !element.matches(":defined")) { element.replaceWith(...element.childNodes); }
  });
  each("pre br", function (end) { end.replaceWith("\n"); });
  /* A list can count down, which ODF doesn't know. So each item of such a list says its number. */
  each("ol[reversed]", function (list) {
    var items = Array.from(list.children).filter(function (item) { return item.matches("li"); });
    var number = list.hasAttribute("start") ? list.start : items.length;
    items.forEach(function (item) {
      if (item.hasAttribute("value")) { number = item.value; }
      item.setAttribute("value", number);
      number -= 1;
    });
  });

  /* A note hangs on the first sign of the line beside which the PDF has it, so it goes to the next page with that line. The
     build says on which page each one stands, and how far below the top of its block, as if the pages were one. LibreOffice
     lets two notes lie on each other when the lines between them break in another way. So a note that stands close below
     another one hangs on the same sign. */
  var hooks = Array.from(document.querySelectorAll("div.text :is(p, h2, h3, h4, h5, h6, dt, dd, li)")).filter(function (hook) {
    if (hook.closest("table, .term-note, dl.glossary, div.index, dt.sig, summary")) { return false; }
    return Array.from(hook.childNodes).some(function (child) { return child.nodeType === Node.TEXT_NODE && child.data.trim(); });
  });
  function lineAt(hook, height) {
    var walk = document.createTreeWalker(hook, NodeFilter.SHOW_TEXT), range = document.createRange(), found = null, bottom = -Infinity;
    var spacing = parseFloat(getComputedStyle(hook).lineHeight);
    while (walk.nextNode()) {
      var node = walk.currentNode;
      if (node.parentElement.closest("p, h2, h3, h4, h5, h6, dt, dd, li") !== hook) { continue; }
      for (var place = 0; place < node.length; place += 1) {
        range.setStart(node, place);
        range.setEnd(node, place + 1);
        var box = range.getBoundingClientRect(), top = box.top + box.height / 2 - spacing / 2;
        if (!box.height || box.top < bottom - box.height / 2) { continue; }
        if (found && top > height + 2) { return found; }
        found = { node: node, place: place, top: top };
        bottom = box.bottom;
      }
    }
    return found;
  }
  var places = JSON.parse(body.getAttribute("data-notes") || "{}"), above = null;
  each(".term-note", function (note) {
    var block = note, section = note.closest("section"), page = places[note.id][0];
    while (block.matches(".term-note")) { block = block.nextElementSibling; }
    var height = block.getBoundingClientRect().top + places[note.id][1] * point, end = height + note.getBoundingClientRect().height;
    var mark = document.createElement("span");
    mark.setAttribute("data-note", note.id);
    if (above && above.page === page && above.section === section && height - above.end < 24 * point) {
      mark.setAttribute("data-down", toPoints(height - above.top));
      above.mark.after(mark);
      above = { mark: mark, top: above.top, end: end, page: page, section: section };
      return;
    }
    var hook = hooks.filter(function (one) { return one.closest("section") === section && one.getBoundingClientRect().top <= height + 2; }).pop();
    if (!hook) {
      // No words stand beside or above it, such as at a table right below a chapter's title. So it hangs on an empty
      // paragraph before its block.
      var holding = document.createElement("p"), begin = block.getBoundingClientRect().top;
      holding.className = "place-of-note";
      holding.append(mark);
      block.before(holding);
      mark.setAttribute("data-down", toPoints(height - begin));
      above = { mark: mark, top: begin, end: end, page: page, section: section };
      return;
    }
    var line = lineAt(hook, height);
    mark.setAttribute("data-down", toPoints(Math.max(0, height - line.top)));
    // A frame can't stand inside of a link, so it hangs on whatever holds the first sign of the line in this block.
    var holder = line.node;
    while (holder.parentElement !== hook) { holder = holder.parentElement; }
    if (holder === line.node) {
      var range = document.createRange();
      range.setStart(line.node, line.place);
      range.insertNode(mark);
    } else if (holder.matches(".formula")) { hook.prepend(mark); } else { holder.before(mark); }
    above = { mark: mark, top: line.top, end: end, page: page, section: section };
  });

  /* The width of each column of a table, and the column in which each cell begins. Cells can span rows and columns. */
  each("table", function (table) {
    var taken = [], edges = [], begin = table.getBoundingClientRect().left;
    Array.from(table.rows).forEach(function (row, number) {
      var column = 0;
      Array.from(row.cells).forEach(function (cell) {
        while ((taken[number] || [])[column]) { column += 1; }
        cell.setAttribute("data-column", column);
        for (var below = number; below < Math.min(number + cell.rowSpan, table.rows.length); below += 1) {
          taken[below] = taken[below] || [];
          for (var beside = column; beside < column + cell.colSpan; beside += 1) { taken[below][beside] = true; }
        }
        var box = cell.getBoundingClientRect();
        edges[column] = box.left - begin;
        edges[column + cell.colSpan] = box.right - begin;
        column += cell.colSpan;
      });
    });
    var widths = [], last = 0;
    for (var edge = 1; edge < edges.length; edge += 1) {
      // No cell ends at this edge, so its columns share the width up to the next one.
      if (edges[edge] === undefined) { continue; }
      for (var part = last; part < edge; part += 1) { widths.push(toMillimetres((edges[edge] - (edges[last] || 0)) / (edge - last))); }
      last = edge;
    }
    table.setAttribute("data-columns", widths.join(" "));
    var first = table.querySelector("th:not(:last-child), td:not(:last-child)");
    if (first) { table.setAttribute("data-gap", toMillimetres(parseFloat(getComputedStyle(first).paddingInlineEnd))); }
  });

  /* The places in a line of folded code at which its next rows begin. */
  each(".code-line:has(.goes-on)", function (line) {
    line.querySelectorAll(".goes-on").forEach(function (mark) { mark.remove(); });
    var walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT), range = document.createRange();
    var rows = [], count = 0, bottom = null;
    while (walk.nextNode()) {
      for (var place = 0; place < walk.currentNode.length; place += 1) {
        range.setStart(walk.currentNode, place);
        range.setEnd(walk.currentNode, place + 1);
        var box = range.getBoundingClientRect();
        if (box.height) {
          if (bottom !== null && box.top > bottom - box.height / 2) { rows.push(count + place); }
          bottom = box.bottom;
        }
      }
      count += walk.currentNode.length;
    }
    line.setAttribute("data-rows", rows.join(" "));
  });

  /* The browser also shows what stands in no text of the page: words of a stylesheet, the value of a field, a picture behind
     words. The words get into the text. Whatever this page can't read as words stops the ODT. */
  function wordsOf(style, depth) {
    if (style.display === "none" || style.visibility !== "visible" || style.opacity === "0") { return ""; }
    var quotes = Array.from(style.quotes.matchAll(/"((?:\\.|[^"\\])*)"/g), function (found) { return found[1]; });
    var pair = 2 * Math.min(depth, quotes.length / 2 - 1);
    var parts = Array.from(style.content.matchAll(/"((?:\\.|[^"\\])*)"|(open|close)-quote|[^\s"]+/g), function (found) {
      return found[1] !== undefined ? found[1] : found[2] && quotes[pair + (found[2] === "close" ? 1 : 0)];
    });
    return parts.includes(undefined) ? null : parts.join("").replace(/\\(?:([0-9a-f]+) |(.))/g, function (whole, number, sign) {
      return number ? String.fromCodePoint(parseInt(number, 16)) : sign;
    });
  }
  each("body *", function (element) {
    if (isInDrawing(element) || element.matches("img, svg")) { return; }
    var style = getComputedStyle(element);
    [["::before", "prepend"], ["::after", "append"]].forEach(function (side) {
      var made = getComputedStyle(element, side[0]), depth = 0;
      if (/^(none|normal)$/.test(made.content)) { return; }
      for (var around = element.parentElement; around; around = around.parentElement) { depth += around.matches("q"); }
      var words = wordsOf(made, depth);
      if (words === null) { tell(element, "A stylesheet writes " + made.content + " here, and the ODT has no way to hold that. Write it into the page."); return; }
      // Words that have a line of their own must not run into the others.
      if (words) { element[side[1]](made.display === "inline" ? words : " " + words + " "); }
    });
    if (style.content !== "normal" || /url\(/.test(style.backgroundImage + style.listStyleImage)) {
      tell(element, "A stylesheet puts a picture here, and the ODT would lose it. Write it as a picture of the page.");
    }
    if (element.matches(":is(ul, ol) > li") && (style.listStyleType !== getComputedStyle(element.parentElement).listStyleType || getComputedStyle(element, "::marker").content !== "normal")) {
      tell(element, "An item has another sign than its list, and the ODT gives them all the same one. Set the sign for the whole list.");
    }
    if (element.shadowRoot) { tell(element, "Words stand here in a tree of their own, which the ODT doesn't see. Write them into the page."); }
  });
  /* What is hidden keeps its room on paper, and nobody reads it. An element within it can be visible again, but nothing is
     seen in one that is transparent. */
  function isHidden(element) {
    if (getComputedStyle(element).visibility !== "visible") { return true; }
    for (var around = element; around; around = around.parentElement) { if (getComputedStyle(around).opacity === "0") { return true; } }
    return false;
  }
  var texts = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    if (!texts.currentNode.parentElement.closest("svg") && isHidden(texts.currentNode.parentElement)) { texts.currentNode.data = ""; }
  }
  each("svg, img, input", function (element) { if (!isInDrawing(element) && isHidden(element)) { element.remove(); } });
  each("input:not([type=checkbox], [type=radio])", function (field) {
    var words = field.value || field.placeholder;
    // An empty field for words is an empty box on paper too. A button without words has some of the browser's.
    if (/^(text|search|url|tel|email|number|button)$/.test(field.type) || (words && /^(submit|reset)$/.test(field.type))) {
      if (words) { field.replaceWith(words); }
    } else { tell(field, "The field <input type=" + field.type + "> shows something here that the ODT can't hold. Put words or a picture in its place."); }
  });

  /* A drawing gets the values of its stylesheet as attributes, since LibreOffice reads only the plainest rules. It also
     measures the words of a drawing before it knows their typeface, so each word says where it begins. */
  var inherited = ["fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-dashoffset",
    "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "font-size", "font-weight", "font-style", "font-family", "text-anchor",
    "letter-spacing", "marker-start", "marker-mid", "marker-end", "visibility", "color"];
  var own = {
    "opacity": "1", "display": "inline", "clip-path": "none", "mask": "none", "filter": "none", "stop-color": "rgb(0, 0, 0)",
    "stop-opacity": "1", "dominant-baseline": "auto", "text-decoration-line": "none"
  };
  function valueOf(style, name) {
    var value = style.getPropertyValue(name).replace(/url\("([^"]*)"\)/g, "url($1)");
    return name === "font-family" ? value.split(",")[0].replace(/["']/g, "").trim() : value;
  }
  var names = new Set(Array.from(document.querySelectorAll("[id]"), function (element) { return element.id; }));
  function standalone(drawing) {
    var copy = drawing.cloneNode(true), box = drawing.getBoundingClientRect();
    var elements = [drawing, ...drawing.querySelectorAll("*")], copies = [copy, ...copy.querySelectorAll("*")];
    elements.forEach(function (element, index) {
      if (!(element instanceof SVGElement)) { return; }
      var style = getComputedStyle(element), around = element === drawing ? null : getComputedStyle(element.parentElement);
      inherited.forEach(function (name) {
        var value = valueOf(style, name);
        if (around === null || value !== valueOf(around, name) || element.hasAttribute(name)) { copies[index].setAttribute(name, value); }
      });
      Object.keys(own).forEach(function (name) {
        var value = valueOf(style, name);
        if (value !== own[name] && !(name === "display" && value === "block")) {
          copies[index].setAttribute(name === "text-decoration-line" ? "text-decoration" : name, value);
        }
      });
      if (element.matches("text, tspan[x], tspan[dx]") && element.textContent.trim() && element.getNumberOfChars()) {
        copies[index].setAttribute("x", element.getStartPositionOfChar(0).x.toFixed(3));
        copies[index].setAttribute("text-anchor", "start");
        // That place holds the first shift already.
        if (element.hasAttribute("dx")) { copies[index].setAttribute("dx", element.getAttribute("dx").replace(/^\s*[^\s,]+/, "0")); }
      }
      // A browser shows one part of a switch, and LibreOffice could show another one.
      if (element.matches("switch > *") && !element.getClientRects().length) { copies[index].setAttribute("display", "none"); }
      ["class", "style", "role", "aria-label", "aria-hidden", "data-source", "data-raw", "data-drawing"].forEach(function (name) { copies[index].removeAttribute(name); });
    });
    // A symbol or a colour can stand in another drawing of the page, which this file doesn't have.
    [copy, ...copy.querySelectorAll("*:not(a)")].forEach(function (element) {
      Array.from(element.attributes).forEach(function (attribute) {
        var found = /^#(.+)$/.exec(attribute.localName === "href" ? attribute.value : "") || /url\(["']?#([^"')]+)/.exec(attribute.value);
        if (found && names.has(found[1]) && found[1] !== copy.id && !copy.querySelector("#" + CSS.escape(found[1]))) {
          tell(drawing, "The drawing uses #" + found[1] + " out of another drawing, and the ODT would show nothing there. Put it into this one.");
        }
      });
    });
    copy.querySelectorAll("style, script").forEach(function (part) { part.remove(); });
    if (!copy.hasAttribute("viewBox")) { copy.setAttribute("viewBox", "0 0 " + box.width + " " + box.height); }
    copy.setAttribute("width", toMillimetres(box.width) + "mm");
    copy.setAttribute("height", toMillimetres(box.height) + "mm");
    // A page can hold control characters, and a file of its own must not.
    var bytes = new TextEncoder().encode(new XMLSerializer().serializeToString(copy).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, ""));
    return "data:image/svg+xml;base64," + btoa(Array.from(bytes, function (byte) { return String.fromCharCode(byte); }).join(""));
  }
  each("svg, img", function (picture) {
    if (isInDrawing(picture)) { return; }
    // Without an address it is a name in angle brackets, and it shows nothing.
    if (picture.matches("img") && !picture.getAttribute("src")) { picture.remove(); return; }
    var box = picture.getBoundingClientRect(), image = document.createElement("img");
    // Raw HTML can have this name too, so it counts only for a picture that the build has copied.
    var pixels = picture.getAttribute("data-pixels");
    if (!/^_images\/(?!.*%2f)[^\/]+$/i.test(pixels)) { pixels = null; }
    image.setAttribute("src", picture.matches("img") ? picture.src : pixels ? new URL(pixels, document.baseURI).href : standalone(picture));
    // The drawing on a cover can have a description in its file, and the page hides it.
    var said = picture.getAttribute("alt") || picture.getAttribute("aria-label") || "";
    image.setAttribute("alt", picture.getAttribute("aria-hidden") === "true" ? "" : said);
    image.setAttribute("data-width", toMillimetres(box.width));
    image.setAttribute("data-height", toMillimetres(box.height));
    ["id", "data-source", "data-raw"].forEach(function (name) {
      if (picture.hasAttribute(name)) { image.setAttribute(name, picture.getAttribute(name)); }
    });
    // A picture that has a line of its own, and none within a sentence.
    if (getComputedStyle(picture).display === "block") { image.setAttribute("data-block", ""); }
    picture.replaceWith(image);
  });
  each("style", function (rules) { rules.remove(); });
}
