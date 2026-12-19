window.addEventListener("scroll", function () {
  document.querySelectorAll(".parallax").forEach(function (el) {
    var speed = parseFloat(el.dataset.speed);
    el.style.top = window.scrollY * speed + "px";
  });
  document.querySelectorAll(".reveal").forEach(function (el) {
    var rect = el.getBoundingClientRect();
    if (rect.top < window.innerHeight - 80) el.classList.add("visible");
  });
});
