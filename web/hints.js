(function () {
  'use strict';

  const tip = document.getElementById('tooltip');
  let anchor;
  let previousDescription;
  let pinned = false;
  let hideTimer;

  function dismiss() {
    clearTimeout(hideTimer);
    if (anchor) {
      if (previousDescription === null) anchor.removeAttribute('aria-describedby');
      else anchor.setAttribute('aria-describedby', previousDescription);
    }
    anchor = null;
    pinned = false;
    tip.hidden = true;
  }

  function position() {
    if (!anchor?.isConnected) {
      dismiss();
      return;
    }

    const margin = 8;
    const bounds = anchor.getBoundingClientRect();
    tip.style.left = tip.style.top = '0px';
    const { width, height } = tip.getBoundingClientRect();
    const left = Math.min(window.innerWidth - width - margin, Math.max(margin, bounds.left));
    const below = bounds.bottom + margin;
    const top = below + height <= window.innerHeight - margin
      ? below : Math.max(margin, bounds.top - height - margin);
    tip.style.left = Math.max(margin, left) + 'px';
    tip.style.top = top + 'px';
  }

  function show(target, pin = false) {
    if (!target.dataset.tip) return;
    clearTimeout(hideTimer);
    if (target !== anchor) {
      dismiss();
      anchor = target;
      previousDescription = target.getAttribute('aria-describedby');
      target.setAttribute('aria-describedby', [previousDescription, 'tooltip'].filter(Boolean).join(' '));
    }
    pinned = pin;
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    position();
  }

  function scheduleHide() {
    if (pinned || document.activeElement === anchor) return;
    clearTimeout(hideTimer);
    hideTimer = setTimeout(dismiss, 120);
  }

  document.addEventListener('pointerover', event => {
    const target = event.target.closest('[data-tip]');
    if (event.pointerType !== 'touch' && target && (!pinned || anchor === target)) show(target, pinned);
  });
  document.addEventListener('pointerout', event => {
    if (anchor?.contains(event.target) && !anchor.contains(event.relatedTarget) && !tip.contains(event.relatedTarget)) {
      scheduleHide();
    }
  });
  tip.addEventListener('pointerenter', () => clearTimeout(hideTimer));
  tip.addEventListener('pointerleave', event => {
    if (!anchor?.contains(event.relatedTarget)) scheduleHide();
  });
  document.addEventListener('focusin', event => {
    const target = event.target.closest('[data-tip]');
    if (target) show(target, target === anchor && pinned);
    else if (!tip.contains(event.target)) dismiss();
  });
  document.addEventListener('focusout', event => {
    if (anchor?.contains(event.target) && !anchor.matches(':hover') && !tip.matches(':hover')) {
      hideTimer = setTimeout(dismiss, 120);
    }
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-hint-button]');
    if (button?.dataset.tip) {
      if (anchor === button && pinned) dismiss();
      else show(button, true);
    } else if (!anchor?.contains(event.target) && !tip.contains(event.target)) {
      dismiss();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') dismiss();
  });
  document.addEventListener('wordle:hide-hints', dismiss);
  window.addEventListener('resize', () => { if (anchor) position(); });
  window.addEventListener('scroll', () => { if (anchor) position(); }, true);
})();
