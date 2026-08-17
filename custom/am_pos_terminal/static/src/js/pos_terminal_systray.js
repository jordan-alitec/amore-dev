/** @odoo-module **/

import { Component, onMounted, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { browser } from "@web/core/browser/browser";
import { session } from "@web/session";

export class PosTerminalSystray extends Component {
    setup() {
        this.orm = useService("orm");
        this.user = useService("user");
        this.company = useService("company");
        this.state = useState({ saving: false });
        const data = session.pos_terminal_switcher || { current_id: false, terminals: [] };
        const rawTerminals = data.terminals || [];
        this.currentId = data.current_id || false;
        this.visibleTerminals = this._sortedVisibleTerminals(rawTerminals);
        this.currentTerminal =
            this.visibleTerminals.find((t) => t.id === this.currentId) || null;

        onMounted(() => {
            this._applyNavbarAccent(this.currentTerminal?.color);
        });
    }

    /**
     * Terminals for the current company switcher: company-specific rows match cids;
     * empty company_id means "all companies" and always matches.
     */
    /**
     * Same company filter as before, then explicit sort by sequence/name so the dropdown
     * matches `am.pos.terminal` ordering even if the session payload order differs.
     */
    _sortedVisibleTerminals(terminals) {
        const allowed = new Set(
            (this.company.allowedCompanyIds || []).map((id) => Number(id))
        );
        const filtered = terminals.filter((t) => {
            const cid = t.company_id;
            if (cid === false || cid === null || cid === undefined) {
                return true;
            }
            return allowed.has(Number(cid));
        });
        return filtered.sort((a, b) => {
            const sa = a.sequence != null ? Number(a.sequence) : 10;
            const sb = b.sequence != null ? Number(b.sequence) : 10;
            if (sa !== sb) {
                return sa - sb;
            }
            return String(a.name || "").localeCompare(String(b.name || ""), undefined, {
                sensitivity: "base",
            });
        });
    }

    get label() {
        if (this.currentTerminal) {
            return this.currentTerminal.name;
        }
        return this.env._t("Terminal");
    }

    async selectTerminal(terminalId) {
        if (this.state.saving || terminalId === this.currentId) {
            return;
        }
        this.state.saving = true;
        try {
            await this.orm.write("res.users", [this.user.userId], {
                context_pos_terminal_id: terminalId || false,
            });
            browser.location.reload();
        } finally {
            this.state.saving = false;
        }
    }

    /**
     * Tint `.o_main_navbar` with the terminal color so the active terminal is obvious at a glance.
     */
    _applyNavbarAccent(color) {
        const nav = document.querySelector(".o_main_navbar");
        if (!nav) {
            return;
        }
        const cls = "o_am_pos_terminal_navbar";
        if (!color) {
            nav.classList.remove(cls);
            nav.style.borderBottom = "";
            nav.style.backgroundImage = "";
            nav.style.removeProperty("--am-pos-terminal-accent");
            return;
        }
        nav.classList.add(cls);
        nav.style.setProperty("--am-pos-terminal-accent", color);
        nav.style.background = `${color}`;
        // const rgb = this._parseCssColorToRgb(color);
        // if (rgb) {
        //     const { r, g, b } = rgb;
        //     nav.style.backgroundImage = [
        //         "linear-gradient(",
        //         "180deg,",
        //         `rgba(${r},${g},${b},0.42) 0%,`,
        //         `rgba(${r},${g},${b},0.18) 45%,`,
        //         `rgba(${r},${g},${b},0.07) 100%`,
        //         ")",
        //     ].join(" ");
        // } else {
        //     nav.style.backgroundImage = "";
        // }
    }

    /**
     * @returns {{r: number, g: number, b: number}|null}
     */
    _parseCssColorToRgb(color) {
        if (!color || typeof color !== "string") {
            return null;
        }
        const s = color.trim();
        const hex = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(s);
        if (hex) {
            return {
                r: parseInt(hex[1], 16),
                g: parseInt(hex[2], 16),
                b: parseInt(hex[3], 16),
            };
        }
        const rgbFn = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i.exec(s);
        if (rgbFn) {
            return { r: +rgbFn[1], g: +rgbFn[2], b: +rgbFn[3] };
        }
        return null;
    }
}
PosTerminalSystray.template = "am_pos_terminal.PosTerminalSystray";
PosTerminalSystray.components = { Dropdown, DropdownItem };

export const posTerminalSystrayItem = {
    Component: PosTerminalSystray,
    isDisplayed(env) {
        if (!env.services.user.userId) {
            return false;
        }
        const data = session.pos_terminal_switcher;
        const terminals = data?.terminals || [];
        if (!terminals.length) {
            return false;
        }
        const allowed = new Set(
            (env.services.company.allowedCompanyIds || []).map((id) => Number(id))
        );
        return terminals.some((t) => {
            const cid = t.company_id;
            if (cid === false || cid === null || cid === undefined) {
                return true;
            }
            return allowed.has(Number(cid));
        });
    },
};

registry.category("systray").add("am_pos_terminal.Switcher", posTerminalSystrayItem, { sequence: 2 });
