// Suffa Billing - Minimal UI JavaScript

document.addEventListener('DOMContentLoaded', function () {
    const toggleBtn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', function () {
            sidebar.classList.toggle('show');
        });
    }

    if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
    }

    // Reusable Modal Controller
    function openModal(modal) {
        if (!modal) return;
        modal.classList.add('is-open');
        modal.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';
        const firstInput = modal.querySelector('input:not([type="hidden"]), select, textarea, button');
        if (firstInput) firstInput.focus();
    }

    function closeModal(modal) {
        if (!modal) return;
        modal.classList.remove('is-open');
        modal.setAttribute('aria-hidden', 'true');
        if (!document.querySelector('.app-modal-backdrop.is-open')) {
            document.body.style.overflow = '';
        }
    }

    document.querySelectorAll('[data-modal-open]').forEach(function (trigger) {
        trigger.addEventListener('click', function () {
            const modalId = trigger.getAttribute('data-modal-open');
            openModal(document.getElementById(modalId));
        });
    });

    // Edit Product Modal Trigger (prefills all 6 fields and wires Delete button)
    document.querySelectorAll('[data-edit-product-url]').forEach(function (trigger) {
        trigger.addEventListener('click', function () {
            const modal = document.getElementById('editProductModal');
            const form = document.getElementById('editProductForm');
            if (!modal || !form) return;

            form.action = trigger.getAttribute('data-edit-product-url');
            document.getElementById('edit_product_name').value = trigger.getAttribute('data-name') || '';
            document.getElementById('edit_product_description').value = trigger.getAttribute('data-description') || '';
            document.getElementById('edit_product_mrp').value = trigger.getAttribute('data-mrp') || '';
            document.getElementById('edit_product_purchase_rate').value = trigger.getAttribute('data-purchase-rate') || '';
            document.getElementById('edit_product_dealer_rate').value = trigger.getAttribute('data-dealer-rate') || '';
            document.getElementById('edit_product_stock_count').value = trigger.getAttribute('data-stock-count') || '';

            const deleteBtn = document.getElementById('editProductDeleteBtn');
            if (deleteBtn) {
                deleteBtn.setAttribute('data-delete-url', trigger.getAttribute('data-delete-product-url') || '');
                deleteBtn.setAttribute('data-delete-name', trigger.getAttribute('data-name') || 'this product');
            }

            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn) submitBtn.disabled = false;
            openModal(modal);
        });
    });

    // Reusable Delete Confirmation Modal Triggers
    document.querySelectorAll('[data-delete-url]').forEach(function (trigger) {
        trigger.addEventListener('click', function () {
            const modal = document.getElementById('deleteConfirmModal');
            const form = document.getElementById('deleteConfirmForm');
            const nameEl = document.getElementById('deleteConfirmName');
            if (!modal || !form) return;
            form.action = trigger.getAttribute('data-delete-url');
            if (nameEl) {
                nameEl.textContent = trigger.getAttribute('data-delete-name') || 'this record';
            }
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn) submitBtn.disabled = false;
            openModal(modal);
        });
    });

    document.querySelectorAll('[data-modal-close]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            closeModal(btn.closest('.app-modal-backdrop'));
        });
    });

    document.querySelectorAll('.app-modal-backdrop').forEach(function (backdrop) {
        backdrop.addEventListener('click', function (e) {
            if (e.target === backdrop) {
                closeModal(backdrop);
            }
        });
        if (backdrop.getAttribute('data-auto-open') === 'true') {
            openModal(backdrop);
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            document.querySelectorAll('.app-modal-backdrop.is-open').forEach(closeModal);
        }
    });

    // Prevent accidental double form submissions inside modals
    document.querySelectorAll('.app-modal-dialog form').forEach(function (form) {
        form.addEventListener('submit', function () {
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn && !submitBtn.disabled) {
                submitBtn.disabled = true;
            }
        });
    });

    // Centralized Toast Notifications (per-type duration & manual close)
    function dismissToast(toastEl) {
        if (!toastEl || toastEl.classList.contains('is-hiding')) return;
        toastEl.classList.add('is-hiding');
        setTimeout(function () {
            toastEl.remove();
        }, 260);
    }

    document.querySelectorAll('.app-toast').forEach(function (toastEl) {
        const closeBtn = toastEl.querySelector('.app-toast-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', function () {
                dismissToast(toastEl);
            });
        }
        const duration = parseInt(toastEl.getAttribute('data-duration') || '3000', 10);
        setTimeout(function () {
            dismissToast(toastEl);
        }, duration);
    });

    // Global Phone Number Input Guard (digits only, max 10 digits, paste-safe)
    document.querySelectorAll('input[type="tel"]').forEach(function (input) {
        input.addEventListener('input', function () {
            const cleaned = input.value.replace(/\D/g, '').slice(0, 10);
            if (input.value !== cleaned) {
                input.value = cleaned;
            }
        });
    });

    // Global Flash Alerts: auto-dismiss after 4s and manual close
    function dismissAlert(alertEl) {
        if (!alertEl || alertEl.classList.contains('is-hiding')) return;
        alertEl.classList.add('is-hiding');
        setTimeout(function () {
            alertEl.remove();
        }, 300);
    }

    document.querySelectorAll('.app-alert').forEach(function (alertEl) {
        const closeBtn = alertEl.querySelector('.app-alert-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', function () {
                dismissAlert(alertEl);
            });
        }
        setTimeout(function () {
            dismissAlert(alertEl);
        }, 4000);
    });
});
