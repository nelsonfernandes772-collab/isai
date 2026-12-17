// Switch visible tab panel and active tab button inside Customer and Staff portals.
function switchTab(tabId, btnEl) {
    var panels = document.querySelectorAll(".tab-panel");
    for (var i = 0; i < panels.length; i++) {
        panels[i].classList.remove("active");
    }
    var buttons = document.querySelectorAll(".tab-btn");
    for (var j = 0; j < buttons.length; j++) {
        buttons[j].classList.remove("active");
    }
    var target = document.getElementById(tabId);
    if (target) {
        target.classList.add("active");
    }
    if (btnEl) {
        btnEl.classList.add("active");
    }
}
