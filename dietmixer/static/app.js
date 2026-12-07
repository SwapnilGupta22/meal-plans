// Progressive enhancement only. Every flow works without JavaScript.
(function () {
  "use strict";

  // Serving preset -> grams helper
  document.querySelectorAll("[data-serving-select]").forEach(function (select) {
    select.addEventListener("change", function () {
      var grams = select.options[select.selectedIndex].getAttribute("data-grams");
      var target = document.getElementById(select.getAttribute("data-serving-select"));
      if (target && grams) { target.value = grams; }
    });
  });

  // Confirm destructive actions
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) { event.preventDefault(); }
    });
  });

  // Voice input (progressive enhancement: only if the browser supports it)
  document.querySelectorAll("[data-voice-for]").forEach(function (button) {
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) { button.hidden = true; return; }
    var target = document.getElementById(button.getAttribute("data-voice-for"));
    if (!target) { button.hidden = true; return; }
    button.addEventListener("click", function () {
      var recognition = new Recognition();
      recognition.lang = "en-IN";
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;
      button.disabled = true;
      button.textContent = "Listening…";
      recognition.onresult = function (event) {
        var text = event.results[0][0].transcript;
        target.value = (target.value ? target.value + " " : "") + text;
        target.focus();
      };
      recognition.onerror = function () { button.textContent = "Voice unavailable"; };
      recognition.onend = function () {
        button.disabled = false;
        button.textContent = "Speak instead";
      };
      try { recognition.start(); } catch (err) { button.disabled = false; button.textContent = "Speak instead"; }
    });
  });

  // Installable PWA: cache static shell only; never cache private pages.
  if ("serviceWorker" in navigator && window.isSecureContext) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }
})();
