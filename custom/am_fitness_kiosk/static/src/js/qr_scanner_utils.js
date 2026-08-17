/**
 * QR Scanner Utilities
 * 
 * Provides a small, focused set of utilities for processing QR code data:
 * - Fast member number extraction from plain text
 * - Simple JSON payload support (for legacy/diagnostic use)
 * 
 * @author Alitec PTE LTD
 */

odoo.define('am_fitness_kiosk.qr_scanner_utils', function (require) {
    "use strict";

    /**
     * QR Scanner Utilities Module
     *
     * Kept intentionally small:
     *  - In normal kiosk flow we prefer encrypted payloads handled on the
     *    server; this module is only used as a lightweight fallback.
     */
    var QRScannerUtils = {
        /**
         * Process QR code data to extract a membership number in a simple,
         * predictable way.
         *
         * Priority:
         *  1) JSON with member_id
         *  2) Obvious membership patterns (e.g. BJ / NMC prefixes)
         *  3) Generic alphanumeric fallback
         *
         * @param {string} payload - Raw QR code data
         * @returns {{success: boolean, memberNumber?: string, dataType?: string, decryptedData?: Object, error?: string}}
         */
        processQrCodeData: function (payload) {
            if (!payload) {
                return { success: false, error: 'No data received' };
            }

            var rawData = payload.toString().trim();

            // Opaque kiosk tokens must be validated on the backend, which also
            // performs expiry, location, branch, and member validation.
            if (rawData.startsWith('kq.')) {
                return {
                    success: false,
                    error: 'Opaque kiosk token must be validated on server',
                };
            }

            // 1) JSON path (legacy / diagnostics)
            if (rawData.startsWith('{') && rawData.indexOf('member_id') !== -1) {
                try {
                    var jsonData = JSON.parse(rawData);
                    if (jsonData && jsonData.member_id) {
                        return {
                            success: true,
                            memberNumber: jsonData.member_id,
                            dataType: 'JSON',
                            decryptedData: jsonData,
                        };
                    }
                } catch (e) {
                    // fall through to text strategies
                }
            }

            // 2) Common membership prefixes (extend as needed)
            var prefixedMatch = rawData.match(/\b(BJ|NMC)[0-9]+\b/i);
            if (prefixedMatch) {
                var memberCode = prefixedMatch[0].toUpperCase();
                return {
                    success: true,
                    memberNumber: memberCode,
                    dataType: 'Prefixed-Extraction',
                    decryptedData: { member_id: memberCode },
                };
            }

            // 3) Generic alphanumeric fallback (last resort)
            var genericMatch = rawData.match(/[A-Za-z0-9]{4,}/);
            if (genericMatch) {
                return {
                    success: true,
                    memberNumber: genericMatch[0],
                    dataType: 'Alphanumeric-Extraction',
                    decryptedData: { member_id: genericMatch[0] },
                };
            }

            return { success: false, error: 'No valid data found' };
        },
    };

    return QRScannerUtils;
});
