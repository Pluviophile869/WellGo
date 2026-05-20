(function () {
  function isMobile() {
    return window.matchMedia('(max-width: 768px)').matches;
  }

  function markActiveNav() {
    var path = window.location.pathname.replace(/\/$/, '') || '/';
    var links = document.querySelectorAll('.nav-link, .navbar-link');
    links.forEach(function (link) {
      var href = link.getAttribute('href');
      if (!href || href === '#') return;
      try {
        var linkPath = new URL(href, window.location.origin).pathname.replace(/\/$/, '') || '/';
        if (path === linkPath || (path !== '/' && linkPath !== '/' && path.indexOf(linkPath) === 0)) {
          link.classList.add('active');
        } else {
          link.classList.remove('active');
        }
      } catch (e) {
        /* ignore invalid href */
      }
    });
  }

  function setupTabBar() {
    var tabBar = document.querySelector('.nav-links') || document.querySelector('.navbar-menu');
    if (!tabBar) return;

    if (!tabBar._wellgoTabBarMeta) {
      tabBar._wellgoTabBarMeta = {
        parent: tabBar.parentNode,
        nextSibling: tabBar.nextSibling
      };
    }

    var meta = tabBar._wellgoTabBarMeta;

    if (isMobile()) {
      if (tabBar.parentNode !== document.body) {
        document.body.appendChild(tabBar);
      }
      tabBar.classList.add('app-tabbar');
      tabBar.setAttribute('role', 'navigation');
      tabBar.setAttribute('aria-label', '主导航');
    } else {
      tabBar.classList.remove('app-tabbar');
      if (meta.parent && tabBar.parentNode === document.body) {
        meta.parent.insertBefore(tabBar, meta.nextSibling);
      }
    }
  }

  function init() {
    document.body.classList.add('app-shell');
    setupTabBar();
    markActiveNav();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.addEventListener('resize', function () {
    setupTabBar();
    markActiveNav();
  });
})();
