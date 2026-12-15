document.addEventListener("DOMContentLoaded", () => {
  const slides = Array.from(document.querySelectorAll(".district-hero-slide"));
  const dots = Array.from(document.querySelectorAll(".hero-dot[data-slide-index]"));

  if (!slides.length) return;

  let current = 0;
  let timer = null;

  function activateSlide(index) {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, idx) => {
      slide.classList.toggle("active", idx === current);
    });
    dots.forEach((dot) => {
      const idx = Number(dot.dataset.slideIndex);
      dot.classList.toggle("active", idx === current);
    });
  }

  function startAutoPlay() {
    stopAutoPlay();
    if (slides.length <= 1) return;
    timer = window.setInterval(() => {
      activateSlide(current + 1);
    }, 6500);
  }

  function stopAutoPlay() {
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
  }

  dots.forEach((dot) => {
    dot.addEventListener("click", () => {
      activateSlide(Number(dot.dataset.slideIndex));
      startAutoPlay();
    });
  });

  activateSlide(0);
  startAutoPlay();
});
