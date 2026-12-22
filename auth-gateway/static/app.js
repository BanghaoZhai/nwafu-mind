(function () {
  "use strict";

  function bindPasswordChecker() {
    var pwEl = document.querySelector("[data-pw-check]");
    if (!pwEl) return;
    var userId = pwEl.getAttribute("data-pw-user") || "";
    var emailId = pwEl.getAttribute("data-pw-email") || "";
    var userEl = userId ? document.getElementById(userId) : null;
    var emailEl = emailId ? document.getElementById(emailId) : null;

    function update() {
      var pw = pwEl.value || "";
      var low = pw.toLowerCase();
      var rLen = pw.length >= 8 && pw.length <= 64;
      var cls =
        (/[A-Z]/.test(pw) ? 1 : 0) +
        (/[a-z]/.test(pw) ? 1 : 0) +
        (/[0-9]/.test(pw) ? 1 : 0) +
        (/[^A-Za-z0-9\s]/.test(pw) ? 1 : 0);
      var rCls = cls >= 3;

      var idents = [];
      if (userEl && userEl.value.trim()) idents.push(userEl.value.trim().toLowerCase());
      if (emailEl && emailEl.value.trim()) {
        var pfx = emailEl.value.trim().toLowerCase().split("@")[0];
        if (pfx) idents.push(pfx);
      }
      var userHit = false;
      for (var k = 0; k < idents.length; k++) {
        var id = idents[k];
        if (id.length >= 2 && low.indexOf(id) !== -1) {
          userHit = true;
          break;
        }
        for (var i = 0; i <= id.length - 3; i++) {
          if (low.indexOf(id.slice(i, i + 3)) !== -1) {
            userHit = true;
            break;
          }
        }
        if (userHit) break;
      }
      var rUser = pw.length > 0 && !userHit;

      var seqHit = false;
      for (var j = 0; j <= low.length - 3; j++) {
        var a = low.charCodeAt(j);
        var b = low.charCodeAt(j + 1);
        var c = low.charCodeAt(j + 2);
        var isDig = a >= 48 && a <= 57 && b >= 48 && b <= 57 && c >= 48 && c <= 57;
        var isLet = a >= 97 && a <= 122 && b >= 97 && b <= 122 && c >= 97 && c <= 122;
        if (isDig || isLet) {
          if ((b - a === 1 && c - b === 1) || (b - a === -1 && c - b === -1)) {
            seqHit = true;
            break;
          }
        }
      }
      var rSeq = pw.length > 0 && !seqHit;

      var repHit = false;
      for (var m = 0; m <= low.length - 3; m++) {
        if (low[m] === low[m + 1] && low[m + 1] === low[m + 2]) {
          repHit = true;
          break;
        }
      }
      var rRep = pw.length > 0 && !repHit;

      var pairs = [
        ["r-len", rLen],
        ["r-cls", rCls],
        ["r-user", rUser],
        ["r-seq", rSeq],
        ["r-rep", rRep],
      ];
      for (var p = 0; p < pairs.length; p++) {
        var li = document.getElementById(pairs[p][0]);
        if (!li) continue;
        li.className = pw.length === 0 ? "" : pairs[p][1] ? "ok" : "bad";
        if (li.firstChild) {
          li.firstChild.textContent = pw.length === 0 ? "○ " : pairs[p][1] ? "✓ " : "✗ ";
        }
      }
    }

    pwEl.addEventListener("input", update);
    if (userEl) userEl.addEventListener("input", update);
    if (emailEl) emailEl.addEventListener("input", update);
    update();
  }

  function bindCaptchaRefresh() {
    var img = document.getElementById("captcha-img");
    var cid = document.getElementById("captcha_id");
    var inp = document.getElementById("captcha_code");
    if (!img || !cid) return;
    img.addEventListener("click", function () {
      fetch("/_gateway/api/captcha", { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data && data.captcha_id && data.image_data_uri) {
            cid.value = data.captcha_id;
            img.src = data.image_data_uri;
            if (inp) inp.value = "";
          }
        })
        .catch(function () {});
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    bindPasswordChecker();
    bindCaptchaRefresh();
  });
})();
