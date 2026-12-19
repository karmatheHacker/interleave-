(() => {
  const button = document.querySelector('#motion');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const apply = on => {
    document.documentElement.toggleAttribute('data-still', !on);
    button.setAttribute('aria-pressed', String(on));
    button.setAttribute('title', on ? 'Pause animation' : 'Play animation');
    window.dispatchEvent(new CustomEvent('interleave-motion', {detail:on}));
  };
  button.addEventListener('click', () => apply(button.getAttribute('aria-pressed') !== 'true'));
  reduce.addEventListener('change', () => apply(!reduce.matches));
  apply(!reduce.matches);
  button.hidden = false;
})();
