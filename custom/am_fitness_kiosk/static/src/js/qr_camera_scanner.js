/**
 * QR Camera Scanner Module
 * 
 * Handles camera-based QR code scanning using Html5Qrcode library.
 * Provides methods for starting/stopping camera scanner and handling QR detection.
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.qr_camera_scanner', function (require) {
    "use strict";

    var core = require('web.core');
    var _t = core._t;

    /**
     * QR Camera Scanner Mixin
     * Provides camera-based QR scanning functionality that can be mixed into components
     */
    var QRCameraScannerMixin = {
        /**
         * Detect iOS/iPadOS devices (including iPadOS desktop UA mode)
         * @returns {boolean}
         */
        _isIOSDevice: function () {
            var ua = window.navigator.userAgent || '';
            var platform = window.navigator.platform || '';
            var touchPoints = window.navigator.maxTouchPoints || 0;
            return /iPad|iPhone|iPod/i.test(ua) ||
                (/Mac/i.test(platform) && touchPoints > 1);
        },

        /**
         * Initialize camera scanner state
         */
        _initCameraScanner: function() {
            this._scanner = {
                active: false,
                html5Scanner: null,
                baseConfig: null,
                onDecode: null,
                onDecodeError: null,
                currentCameraId: null,
                cameraSwitching: false,
            };
        },

        /**
         * Get currently running camera device id from Html5Qrcode if available
         * @returns {string|null}
         */
        _getRunningCameraId: function () {
            if (!this._scanner || !this._scanner.html5Scanner) {
                return null;
            }
            try {
                var runningSettings = this._scanner.html5Scanner.getRunningTrackSettings();
                return (runningSettings && runningSettings.deviceId) ? runningSettings.deviceId : null;
            } catch (e) {
                return null;
            }
        },

        /**
         * Best-effort tuning for iOS camera track (focus/exposure/zoom).
         * iPad front cameras often struggle to autofocus QR at close distance.
         */
        _tuneIOSRunningCamera: async function () {
            if (!this._isIOSDevice() || !this._scanner || !this._scanner.html5Scanner) {
                return;
            }
            try {
                if (typeof this._scanner.html5Scanner.getRunningTrackCapabilities !== 'function' ||
                    typeof this._scanner.html5Scanner.applyVideoConstraints !== 'function') {
                    return;
                }

                var caps = this._scanner.html5Scanner.getRunningTrackCapabilities() || {};
                var constraints = {};

                if (caps.focusMode) {
                    constraints.focusMode = 'continuous';
                }
                if (caps.exposureMode) {
                    constraints.exposureMode = 'continuous';
                }
                if (caps.zoom && typeof caps.zoom.min === 'number' && typeof caps.zoom.max === 'number') {
                    constraints.zoom = Math.min(caps.zoom.max, Math.max(caps.zoom.min, 1.5));
                }

                if (Object.keys(constraints).length) {
                    await this._scanner.html5Scanner.applyVideoConstraints({
                        advanced: [constraints],
                    });
                }
            } catch (e) {
                // Best-effort only: unsupported constraints should not break scanner startup.
            }
        },

        /**
         * Switch camera to the next available device
         * @returns {Promise<boolean>}
         */
        _switchToNextCamera: async function () {
            if (!this._scanner || !this._scanner.active || !this._scanner.html5Scanner) {
                return false;
            }
            if (this._scanner.cameraSwitching) {
                return false;
            }

            try {
                await this._loadQRLibrary();
                if (!window.Html5Qrcode || !window.Html5Qrcode.getCameras) {
                    this._setStatus(_t('Camera switch not supported on this browser.'));
                    return false;
                }

                this._scanner.cameraSwitching = true;
                var cameras = await window.Html5Qrcode.getCameras();
                if (!cameras || cameras.length < 2) {
                    this._setStatus(_t('Only one camera is available.'));
                    return false;
                }

                var currentCameraId = this._scanner.currentCameraId || this._getRunningCameraId();
                var currentIndex = cameras.findIndex((cam) => cam.id === currentCameraId);
                var nextIndex = currentIndex >= 0 ? (currentIndex + 1) % cameras.length : 0;
                var nextCameraId = cameras[nextIndex].id;

                await this._scanner.html5Scanner.stop();
                await this._scanner.html5Scanner.start(
                    nextCameraId,
                    this._scanner.baseConfig || {},
                    this._scanner.onDecode || ((decodedText) => this._onQrDetected(decodedText)),
                    this._scanner.onDecodeError || (() => {})
                );
                await this._tuneIOSRunningCamera();

                this._scanner.currentCameraId = nextCameraId;
                this._setStatus(_t('Camera switched.'));
                return true;
            } catch (error) {
                console.error('Failed to switch camera:', error);
                this._setStatus(_t('Unable to switch camera.'));
                return false;
            } finally {
                this._scanner.cameraSwitching = false;
            }
        },

        /**
         * Load QR library dynamically
         * @returns {Promise} - Promise that resolves with Html5Qrcode library
         */
        _loadQRLibrary: async function () {
            if (window.Html5Qrcode) {
                return window.Html5Qrcode;
            }

            throw new Error(_t('Camera QR scanning is disabled. Please use the hardware scanner.'));
        },

        /**
         * Get preferred camera ID (prefer front camera)
         * @returns {Promise<string|null>} - Camera device ID or null
         */
        _getPreferredCameraId: async function () {
            if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return null;

            const devices = await navigator.mediaDevices.enumerateDevices();
            const videos = devices.filter((d) => d.kind === 'videoinput');
            if (!videos.length) return null;

            // Try to find a front camera by label
            const front = videos.find((d) => /front|user|face/i.test(d.label));

            // Return front camera if found, otherwise fallback to the first one
            return (front || videos[0]).deviceId || null;
        },

        /**
         * Start camera scanner using existing container
         * @returns {Promise} - Promise that resolves when scanner starts
         */
        _startCameraScanner: async function () {
            var self = this;
            var $qrReader = this.$('#fitness-qr-reader');
            var $start = this.$('.o_kiosk_start_scan');
            var $stop = this.$('.o_kiosk_stop_scan');
            
            // Check if required elements exist
            if (!$qrReader.length) {
                console.warn('QR reader element not found, cannot start scanner');
                this._setStatus(_t('Scanner not available - QR reader element missing'));
                return;
            }
            
            if (!$start.length || !$stop.length) {
                console.warn('Scanner control buttons not found');
                this._setStatus(_t('Scanner controls not available'));
                return;
            }

            if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                var secureContextMessage = _t('Camera scanning requires HTTPS or localhost. Please use a secure kiosk URL, or scan with a hardware scanner.');
                this._updateScannerStatus(secureContextMessage, 'warning');
                this._setStatus(secureContextMessage);
                throw new Error(secureContextMessage);
            }

            try {
                await this._loadQRLibrary();
                
                // Create a wrapper div for Html5Qrcode to modify
                $qrReader.empty();
                $qrReader.append('<div id="html5-qrcode-wrapper" style="width:100%;height:100%;"></div>');
               
                // Reduced wait time for faster startup
                await new Promise(resolve => setTimeout(resolve, 50));
                
                // Initialize Html5Qrcode in the wrapper
                this._scanner.html5Scanner = new Html5Qrcode('html5-qrcode-wrapper');
                
                const isIOS = this._isIOSDevice();
                const baseConfig = {
                    // iOS Safari performs better with a lower decode FPS.
                    fps: isIOS ? 12 : 30,
                    // Keep box inside viewport to avoid oversized crop on tablets.
                    qrbox: function (viewfinderWidth, viewfinderHeight) {
                        var minEdge = Math.min(viewfinderWidth, viewfinderHeight);
                        var size = Math.max(220, Math.floor(minEdge * 0.72));
                        return { width: size, height: size };
                    },
                    aspectRatio: 1.0,
                    disableFlip: false,
                    experimentalFeatures: {
                        // iOS BarcodeDetector can fail silently on some builds.
                        useBarCodeDetectorIfSupported: !isIOS
                    },
                    rememberLastUsedCamera: true,
                };
                
                // Add supportedScanTypes if Html5QrcodeScanType is available
                if (window.Html5QrcodeScanType) {
                    baseConfig.supportedScanTypes = [Html5QrcodeScanType.SCAN_TYPE_CAMERA];
                }
                this._scanner.baseConfig = baseConfig;
                this._scanner.onDecode = (decodedText) => this._onQrDetected(decodedText);
                this._scanner.onDecodeError = () => {};

                let started = false;

                // Use preferred order per device: iOS should start with back camera.
                var cameraAttempts = isIOS
                    ? [{ facingMode: 'environment' }, { facingMode: 'user' }, {}]
                    : [{ facingMode: 'user' }, { facingMode: 'environment' }, {}];
                var lastCameraError = null;

                for (const cameraConfig of cameraAttempts) {
                    if (started) {
                        break;
                    }
                    try {
                        await this._scanner.html5Scanner.start(
                            cameraConfig,
                            baseConfig,
                            this._scanner.onDecode,
                            this._scanner.onDecodeError
                        );
                        started = true;
                        this._scanner.currentCameraId = this._getRunningCameraId();
                        await this._tuneIOSRunningCamera();
                    } catch (e) {
                        lastCameraError = e;
                    }
                }

                if (started) {
                    // Ensure Safari/iPad keeps video inline (prevents fullscreen quirks).
                    var videoElement = this.$('#fitness-qr-reader').find('video')[0];
                    if (videoElement) {
                        videoElement.setAttribute('playsinline', 'true');
                        videoElement.setAttribute('webkit-playsinline', 'true');
                        videoElement.setAttribute('autoplay', 'true');
                        videoElement.setAttribute('muted', 'true');
                    }
                    this._scanner.active = true;
                    $start.prop('disabled', true);
                    $stop.prop('disabled', false);
                    this._updateScannerStatus('Camera Active', 'success');
                    // Blur the QR feed until a QR is detected
                    this._toggleQrBlur(true);
                    if (this._isIOSDevice()) {
                        this._setStatus(_t('Tip: If front camera is slow, switch to back camera for faster QR detection.'));
                    }
                    return;
                }
                
                var errorMessage = lastCameraError && lastCameraError.message
                    ? lastCameraError.message
                    : 'Could not start camera with any method';
                throw new Error(errorMessage);
            } catch (error) {
                console.error('Failed to start scanner:', error);
                this._setStatus(_t('Failed to start camera: ') + (error.message || 'Unknown error'));
                throw error;
            }
        },

        /**
         * Stop camera scanner completely (used when navigating away)
         */
        _stopCameraScanner: function () {
            var $start = this.$('.o_kiosk_start_scan');
            var $stop = this.$('.o_kiosk_stop_scan');
            
            if (this._scanner.html5Scanner && this._scanner.active) {
                try {
                    // Get the video element before stopping
                    var $qrReader = this.$('#fitness-qr-reader');
                    var videoElement = $qrReader.find('video')[0];
                    
                    // Stop the scanner completely
                    this._scanner.html5Scanner.stop();
                    
                    // If we have a video element, keep it visible
                    if (videoElement && videoElement.srcObject) {
                        // Keep the video stream active
                    }
                    
                } catch (e) {
                }
            }
            
            this._scanner.active = false;
            
            // Update button states
            if ($start.length) {
                $start.prop('disabled', false);
            }
            if ($stop.length) {
                $stop.prop('disabled', true);
            }
        },

        /**
         * Stop QR scanning silently without any user indication
         */
        _stopQrScanningSilently: function() {
            // Deprecated: we now keep the scanner running and gate detections with a flag.
            // This function is kept for backwards compatibility but does nothing.
        },

        /**
         * Toggle QR blur overlay
         * @param {boolean} enable - Whether to enable blur
         */
        _toggleQrBlur: function(enable) {
            var $overlay = this.$('.o_qr_blur_overlay');
            if ($overlay.length) {
                if (enable) {
                    $overlay.removeClass('d-none');
                } else {
                    $overlay.addClass('d-none');
                }
            }
        },

        /**
         * Toggle QR backdrop blur
         * @param {boolean} enable - Whether to enable backdrop blur
         */
        _toggleQrBackdrop: function(enable) {
            var $overlay = this.$('.o_qr_backdrop_blur');
            if ($overlay.length) {
                if (enable) {
                    $overlay.removeClass('d-none');
                } else {
                    $overlay.addClass('d-none');
                }
            }
        }
    };

    return QRCameraScannerMixin;
});
