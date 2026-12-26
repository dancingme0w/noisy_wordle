(() => {
  'use strict';

  const content = document.getElementById('spec-content');
  const source = globalThis.WordleSpecification;
  if (typeof source !== 'string') {
    const message = document.createElement('p');
    message.textContent = 'Open the Markdown source to read the specification.';
    content.append(message);
    return;
  }
  if (!globalThis.marked) {
    const raw = document.createElement('pre');
    raw.textContent = source;
    content.replaceChildren(raw);
    return;
  }

  const equations = [];
  // Protect the math in the checked-in Markdown from GFM table and inline parsing.
  const markdown = source.replace(/\$\$([\s\S]+?)\$\$|\$([^$\n]+)\$/g, (_, block, inline) => {
    const index = equations.push({
      tex: (block ?? inline).trim(),
      displayMode: block !== undefined,
    }) - 1;
    return 'WORDLESPECMATH' + index + 'END';
  });
  content.innerHTML = globalThis.marked.parse(markdown).replace(
    /WORDLESPECMATH(\d+)END/g,
    '<span data-equation="$1"></span>',
  );
  for (const heading of content.querySelectorAll('h1, h2, h3, h4, h5, h6')) {
    heading.id = heading.textContent.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/-$/, '');
  }
  for (const element of content.querySelectorAll('[data-equation]')) {
    const { tex, displayMode } = equations[Number(element.dataset.equation)];
    if (displayMode) element.classList.add('spec-equation');
    if (globalThis.katex) {
      globalThis.katex.render(tex, element, { displayMode, throwOnError: false });
    } else {
      element.textContent = tex;
    }
  }
  for (const table of content.querySelectorAll('table')) {
    const wrapper = document.createElement('div');
    wrapper.className = 'spec-table';
    table.before(wrapper);
    wrapper.append(table);
  }
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
})();
