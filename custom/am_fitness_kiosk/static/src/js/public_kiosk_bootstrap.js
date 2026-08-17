/**
 * Public kiosk bootstrap.
 *
 * The regular backend kiosk still runs as Odoo client actions. This bootstrap
 * mounts the same widgets on the anonymous /amore/kiosk/<company_registry>
 * page and provides a tiny local action router between kiosk screens.
 */
odoo.define('am_fitness_kiosk.public_kiosk_bootstrap', function (require) {
    "use strict";

    var core = require('web.core');
    var Widget = require('web.Widget');
    var FitnessMainMenu = require('am_fitness_kiosk.fitness_main_menu');
    var FitnessCheckinResults = require('am_fitness_kiosk.fitness_checkin_results');
    var _t = core._t;

    var PublicKioskRoot = Widget.extend({
        init: function () {
            this._super.apply(this, arguments);
            this.currentWidget = null;
        },

        start: function () {
            var self = this;
            return Promise.resolve(this._super.apply(this, arguments)).then(function () {
                if (window.amoreKiosk && window.amoreKiosk.test_results) {
                    return self._openSampleResults();
                }
                return self._openMainMenu();
            });
        },

        _openMainMenu: function () {
            return this._openWidget(FitnessMainMenu, {
                type: 'ir.actions.client',
                tag: 'fitness_main_menu',
                params: {},
            });
        },

        _openSampleResults: function () {
            return this._openWidget(FitnessCheckinResults, {
                type: 'ir.actions.client',
                tag: 'fitness_checkin_results',
                params: {
                    company_image_url: window.amoreKiosk.company && window.amoreKiosk.company.logo_url,
                },
            });
        },

        do_action: function (action) {
            action = action || {};
            if (action.tag === 'fitness_main_menu') {
                return this._openMainMenu();
            }
            if (action.tag === 'fitness_checkin_results') {
                return this._openWidget(FitnessCheckinResults, action);
            }
            return Promise.reject(new Error('Unsupported kiosk action: ' + (action.tag || 'unknown')));
        },

        displayNotification: function (options) {
            options = options || {};
            var title = options.title || _t('Kiosk');
            var message = options.message || '';
            var type = options.type || 'info';
            if (type === 'danger') {
                this._showErrorDialog(title, message);
                return;
            }
            var $notification = $('<div/>', {
                class: 'o_amore_public_kiosk_notification o_amore_public_kiosk_notification_' + type,
            });

            $('<strong/>').text(title).appendTo($notification);
            $('<span/>').text(message).appendTo($notification);
            this.$el.find('.o_amore_public_kiosk_notifications').empty().append($notification);

            setTimeout(function () {
                $notification.fadeOut(250, function () {
                    $notification.remove();
                });
            }, 5000);
        },

        _showErrorDialog: function (title, message) {
            var self = this;
            var $dialog = this.$el.find('.o_amore_kiosk_error_dialog');
            if (!$dialog.length) {
                $dialog = $(
                    '<div class="o_amore_kiosk_error_dialog" role="dialog" aria-modal="true">' +
                        '<div class="o_amore_kiosk_error_scrim"></div>' +
                        '<div class="o_amore_kiosk_error_card">' +
                            '<div class="o_amore_kiosk_error_icon_wrap">' +
                                '<span class="o_amore_kiosk_error_burst o_amore_kiosk_error_burst_one"></span>' +
                                '<span class="o_amore_kiosk_error_burst o_amore_kiosk_error_burst_two"></span>' +
                                '<span class="o_amore_kiosk_error_icon">×</span>' +
                            '</div>' +
                            '<h2 class="o_amore_kiosk_error_title"></h2>' +
                            '<p class="o_amore_kiosk_error_message"></p>' +
                            '<button type="button" class="o_amore_kiosk_error_close">Close</button>' +
                        '</div>' +
                    '</div>'
                );
                this.$el.append($dialog);
                $dialog.find('.o_amore_kiosk_error_close').on('click', function () {
                    self._hideErrorDialog();
                });
            }

            $dialog.find('.o_amore_kiosk_error_title').text(title || _t('Unable to scan QR code'));
            $dialog.find('.o_amore_kiosk_error_message').text(message || '');
            $dialog.addClass('o_amore_kiosk_error_dialog_show');
        },

        _hideErrorDialog: function () {
            this.$el.find('.o_amore_kiosk_error_dialog').removeClass('o_amore_kiosk_error_dialog_show');
        },

        _openWidget: function (WidgetClass, action) {
            var self = this;
            if (this.currentWidget) {
                this.currentWidget.destroy();
                this.currentWidget = null;
            }

            var widget = new WidgetClass(this, action || {});
            widget.do_action = this.do_action.bind(this);
            widget.displayNotification = this.displayNotification.bind(this);
            this.currentWidget = widget;
            this.$el.find('.o_amore_public_kiosk_mount').empty();
            return widget.appendTo(this.$el.find('.o_amore_public_kiosk_mount')).then(function () {
                return self.currentWidget;
            });
        },

        destroy: function () {
            if (this.currentWidget) {
                this.currentWidget.destroy();
                this.currentWidget = null;
            }
            this._super.apply(this, arguments);
        },
    });

    function startPublicKiosk() {
        if (!window.amoreKiosk || !window.amoreKiosk.registry) {
            return;
        }

        var mount = document.getElementById('o_amore_public_kiosk_root');
        if (!mount) {
            return;
        }

        odoo.ready('web.assets_backend.bundle.xml').then(function () {
            var root = new PublicKioskRoot(null);
            root.setElement($(mount));
            root.start().then(function () {
                if (window.amoreKiosk.test_error) {
                    root.displayNotification({
                        type: 'danger',
                        title: window.amoreKiosk.test_error.title || _t('Unable to scan QR code'),
                        message: window.amoreKiosk.test_error.message || '',
                    });
                }
            });
        });
    }

    $(startPublicKiosk);

    return PublicKioskRoot;
});
