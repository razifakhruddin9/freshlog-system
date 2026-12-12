/* =============================================================================
   MODUL UX & AKSESIBILITAS (frontend/js/ux-polish.js)
   - Modal Focus Trap (Tab/Shift+Tab), Escape-to-close, backdrop-click close,
     dan pengembalian fokus ke tombol pemicu saat modal ditutup
   - Aktivasi keyboard (Enter/Space) & aria-current pada navigasi sidebar
   - Backdrop scrim + auto-close sidebar pada tampilan mobile (<= 900px)
   ============================================================================= */
(function (global) {
  const FOCUSABLE_SELECTOR = [
    'a[href]',
    'button:not([disabled])',
    'input:not([disabled]):not([type="hidden"])',
    'select:not([disabled])',
    'textarea:not([disabled])',
    '[tabindex]:not([tabindex="-1"])'
  ].join(', ');

  let activeModal = null;
  let lastTriggerElement = null;

  function isModalVisible(modal) {
    if (!modal) return false;
    if (modal.classList.contains('active')) return true;
    const style = window.getComputedStyle(modal);
    return style.display !== 'none' && style.visibility !== 'hidden';
  }

  function getFocusableElements(container) {
    return Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter((el) => {
      const s = window.getComputedStyle(el);
      return s.display !== 'none' && s.visibility !== 'hidden' && el.offsetParent !== null;
    });
  }

  function closeModalSafely(modal) {
    if (!modal) return;
    const id = modal.id;
    if (id === 'modal-scanner-kamera' && typeof global.tutupScannerKamera === 'function') {
      global.tutupScannerKamera();
      return;
    }
    if (id === 'modal-konfirmasi-aksi-batch' && typeof global.tutupModalKonfirmasiAksiBatch === 'function') {
      global.tutupModalKonfirmasiAksiBatch();
      return;
    }
    if (typeof global.closeModal === 'function' && id) {
      global.closeModal(id);
      return;
    }
    modal.classList.remove('active');
    modal.style.display = 'none';
  }

  function onModalOpened(modal) {
    if (activeModal === modal) return;
    if (document.activeElement && !modal.contains(document.activeElement)) {
      lastTriggerElement = document.activeElement;
    }
    activeModal = modal;
    document.body.classList.add('modal-open');

    requestAnimationFrame(() => {
      const content = modal.querySelector('.modal-content') || modal;
      const focusables = getFocusableElements(content);
      if (focusables.length > 0) {
        focusables[0].focus({ preventScroll: true });
      }
    });
  }

  function onModalClosed(modal) {
    if (activeModal !== modal) return;
    activeModal = null;
    const anyOpen = Array.from(document.querySelectorAll('.modal')).some(isModalVisible);
    if (!anyOpen) {
      document.body.classList.remove('modal-open');
    }
    if (lastTriggerElement && typeof lastTriggerElement.focus === 'function' && document.contains(lastTriggerElement)) {
      lastTriggerElement.focus({ preventScroll: true });
    }
    lastTriggerElement = null;
  }

  function initModalAccessibility() {
    const modals = document.querySelectorAll('.modal');
    modals.forEach((modal) => {
      // Tutup modal saat klik area overlay di luar .modal-content
      modal.addEventListener('click', (e) => {
        if (e.target === modal) {
          closeModalSafely(modal);
        }
      });

      const observer = new MutationObserver(() => {
        if (isModalVisible(modal)) {
          onModalOpened(modal);
        } else {
          onModalClosed(modal);
        }
      });
      observer.observe(modal, { attributes: true, attributeFilter: ['style', 'class'] });
    });

    // Keyboard: Escape menutup modal / sidebar mobile; Tab terkunci di dalam modal
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        if (activeModal && isModalVisible(activeModal)) {
          e.preventDefault();
          closeModalSafely(activeModal);
          return;
        }
        const sidebar = document.getElementById('sidebar');
        if (sidebar && sidebar.classList.contains('active')) {
          closeMobileSidebar();
        }
        return;
      }

      if (e.key === 'Tab' && activeModal && isModalVisible(activeModal)) {
        const content = activeModal.querySelector('.modal-content') || activeModal;
        const focusables = getFocusableElements(content);
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey) {
          if (document.activeElement === first || !content.contains(document.activeElement)) {
            e.preventDefault();
            last.focus();
          }
        } else {
          if (document.activeElement === last || !content.contains(document.activeElement)) {
            e.preventDefault();
            first.focus();
          }
        }
      }
    });
  }

  function closeMobileSidebar() {
    const sidebar = document.getElementById('sidebar');
    const toggle = document.getElementById('menu-toggle');
    const backdrop = document.getElementById('sidebar-backdrop');
    if (sidebar) sidebar.classList.remove('active');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
    if (backdrop) backdrop.classList.remove('active');
  }

  function initSidebarPolish() {
    const sidebar = document.getElementById('sidebar');
    const toggle = document.getElementById('menu-toggle');
    if (!sidebar) return;

    // Buat backdrop scrim untuk mobile drawer
    let backdrop = document.getElementById('sidebar-backdrop');
    if (!backdrop) {
      backdrop = document.createElement('div');
      backdrop.id = 'sidebar-backdrop';
      backdrop.className = 'sidebar-backdrop';
      backdrop.setAttribute('aria-hidden', 'true');
      document.body.appendChild(backdrop);
    }

    backdrop.addEventListener('click', closeMobileSidebar);

    const syncBackdrop = () => {
      const isOpen = sidebar.classList.contains('active');
      backdrop.classList.toggle('active', isOpen);
      if (toggle) toggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    };

    const obs = new MutationObserver(syncBackdrop);
    obs.observe(sidebar, { attributes: true, attributeFilter: ['class'] });

    // Dukungan keyboard Enter/Space & aria-current pada item navigasi sidebar
    const navLinks = sidebar.querySelectorAll('.nav-menu a');
    navLinks.forEach((link) => {
      if (link.classList.contains('active')) {
        link.setAttribute('aria-current', 'page');
      }
      link.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          link.click();
        }
      });
      link.addEventListener('click', () => {
        navLinks.forEach((l) => l.removeAttribute('aria-current'));
        link.setAttribute('aria-current', 'page');
        if (window.innerWidth <= 900) {
          closeMobileSidebar();
        }
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initModalAccessibility();
    initSidebarPolish();
  });
})(window);
