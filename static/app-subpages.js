(function (global) {
  var MOBILE_MQ = window.matchMedia('(max-width: 768px)');

  function isMobile() {
    return MOBILE_MQ.matches;
  }

  function ensureStaticSectionVisible(panelId) {
    if (panelId === 'photo') {
      var el = document.getElementById('staticAnalysisSection');
      if (el) {
        el.style.display = 'block';
      }
    }
  }

  function AppSubpages(rootSelector, defaultPanel) {
    this.root = document.querySelector(rootSelector);
    this.defaultPanel = defaultPanel;
    this.subnav = document.querySelector('[data-app-subnav]');
    this.buttons = this.subnav
      ? Array.prototype.slice.call(this.subnav.querySelectorAll('[data-panel]'))
      : [];
    this.panels = this.root
      ? Array.prototype.slice.call(this.root.querySelectorAll('[data-app-panel]'))
      : [];
    this.current = defaultPanel;
  }

  AppSubpages.prototype.show = function (panelId, options) {
    options = options || {};
    if (!this.root || !panelId) return;

    this.current = panelId;
    var mobile = isMobile();

    this.panels.forEach(function (panel) {
      var active = panel.getAttribute('data-app-panel') === panelId;
      panel.classList.toggle('is-active', mobile && active);
    });

    this.buttons.forEach(function (btn) {
      var active = btn.getAttribute('data-panel') === panelId;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    if (mobile) {
      ensureStaticSectionVisible(panelId);
      if (!options.noScroll) {
        var offset = document.querySelector('.app-subnav');
        var top = offset ? offset.offsetHeight + 60 : 60;
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    }
  };

  AppSubpages.prototype.bind = function () {
    var self = this;
    if (!this.root) return;

    this.buttons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        self.show(btn.getAttribute('data-panel'));
      });
    });

    document.querySelectorAll('[data-app-goto]').forEach(function (el) {
      el.addEventListener('click', function (e) {
        var target = el.getAttribute('data-app-goto');
        if (!target) return;
        e.preventDefault();
        self.show(target);
      });
    });

    function applyLayout() {
      if (!self.root) return;
      var mobile = isMobile();
      document.body.classList.toggle('has-subnav', mobile && !!self.subnav);

      if (mobile) {
        self.show(self.current || self.defaultPanel, { noScroll: true });
      } else {
        self.panels.forEach(function (panel) {
          panel.classList.add('is-active');
        });
      }
    }

    applyLayout();
    MOBILE_MQ.addEventListener('change', applyLayout);
  };

  var instances = {};

  function init(pageKey, rootSelector, defaultPanel) {
    instances[pageKey] = new AppSubpages(rootSelector, defaultPanel);
    instances[pageKey].bind();
    return instances[pageKey];
  }

  global.AppSubpages = {
    init: init,
    get: function (key) {
      return instances[key];
    },
    show: function (pageKey, panelId) {
      if (instances[pageKey]) {
        instances[pageKey].show(panelId);
      }
    }
  };

  document.addEventListener('DOMContentLoaded', function () {
    var page = document.body.getAttribute('data-app-page');
    if (!page) return;
    var root = document.querySelector('[data-app-subpages-root]');
    var def = document.body.getAttribute('data-app-default-panel') || 'overview';
    if (root) {
      init(page, '[data-app-subpages-root]', def);
    }
  });
})(window);
