import http from '@/api/http';
import axios from 'axios';
import { AxiosError } from 'axios';
import { History } from 'history';

const CLEARANCE_OVERLAY_ID = 'danex-clearance-reset-overlay';

const showClearanceResetOverlay = (resetUrl: string, challengeUrl: string, reason?: string) => {
    if (typeof document === 'undefined') {
        window.location.assign(resetUrl || challengeUrl);
        return;
    }

    document.getElementById(CLEARANCE_OVERLAY_ID)?.remove();

    const overlay = document.createElement('div');
    overlay.id = CLEARANCE_OVERLAY_ID;
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-label', 'DANEX clearance recovery');
    overlay.style.cssText = [
        'position:fixed',
        'inset:0',
        'z-index:2147483647',
        'display:grid',
        'place-items:center',
        'padding:22px',
        'background:rgba(3,3,7,.76)',
        'backdrop-filter:blur(18px)',
    ].join(';');

    overlay.innerHTML = `
        <div style="width:min(500px,100%);border:1px solid rgba(242,238,230,.14);border-radius:14px;background:#12110f;box-shadow:0 24px 64px rgba(0,0,0,.5);overflow:hidden;color:#f2eee6;font-family:'IBM Plex Sans',ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
            <div style="display:flex;align-items:center;gap:12px;padding:18px 20px;border-bottom:1px solid rgba(242,238,230,.1);background:#181613;">
                <div style="width:36px;height:36px;border-radius:9px;border:1px solid rgba(242,238,230,.16);background:#12110f;display:grid;place-items:center;">
                    <div style="width:7px;height:7px;border-radius:999px;background:#d8c3b8;"></div>
                </div>
                <div>
                    <div style="font-size:15px;font-weight:600;letter-spacing:-.01em;">Clearance check failed</div>
                    <div style="margin-top:2px;color:#857f75;font-size:11px;letter-spacing:.08em;text-transform:uppercase;">Danex session recovery</div>
                </div>
            </div>
            <div style="padding:20px;">
                <p style="margin:0 0 10px;color:#b0aaa0;line-height:1.55;font-size:13px;">This IP triggered the clearance check three times in under 30 minutes. Resetting clearance removes the stale session binding and starts a clean challenge.</p>
                <p data-reason style="margin:0;color:#857f75;font-size:12px;line-height:1.5;"></p>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:18px;">
                    <button data-action="reset" type="button" style="min-height:42px;border:1px solid #e8e2d6;border-radius:9px;background:#e8e2d6;color:#0a0908;font-weight:600;font-size:12px;letter-spacing:.02em;cursor:pointer;">Reset clearance</button>
                    <button data-action="challenge" type="button" style="min-height:42px;border:1px solid rgba(242,238,230,.16);border-radius:9px;background:transparent;color:#f2eee6;font-weight:500;font-size:12px;letter-spacing:.02em;cursor:pointer;">Open challenge</button>
                </div>
            </div>
        </div>
    `;

    const reasonNode = overlay.querySelector<HTMLElement>('[data-reason]');
    if (reasonNode && reason) {
        reasonNode.textContent = `Reason: ${reason}`;
    }

    overlay.querySelector<HTMLButtonElement>('[data-action="reset"]')?.addEventListener('click', () => {
        window.location.assign(resetUrl || challengeUrl);
    });
    overlay.querySelector<HTMLButtonElement>('[data-action="challenge"]')?.addEventListener('click', () => {
        window.location.assign(challengeUrl || resetUrl);
    });

    document.body.appendChild(overlay);
};

export const setupInterceptors = (history: History) => {
    http.interceptors.response.use(
        (resp) => resp,
        async (error: AxiosError) => {
            const status = error.response?.status || 0;
            const original = (error.config || {}) as any;
            const data = (error.response?.data || {}) as Record<string, any>;

            if (status === 403 && data?.error === 'session_binding_mismatch' && typeof data?.challenge_url === 'string') {
                const challengeUrl = data.challenge_url.trim();
                const resetUrl = typeof data.clearance_reset_url === 'string' ? data.clearance_reset_url.trim() : '';
                const reason = typeof data.reason === 'string' ? data.reason : undefined;
                if (data.show_clearance_reset && resetUrl.length > 0) {
                    showClearanceResetOverlay(resetUrl, challengeUrl, reason);
                    return new Promise(() => undefined);
                }

                if (challengeUrl.length > 0) {
                    window.location.assign(challengeUrl);
                    return new Promise(() => undefined);
                }
            }

            if (status === 419 && !original?._csrfRetried) {
                try {
                    original._csrfRetried = true;
                    await axios.get('/sanctum/csrf-cookie', {
                        withCredentials: true,
                        headers: {
                            'X-Requested-With': 'XMLHttpRequest',
                            Accept: 'application/json',
                        },
                    });

                    return await http.request(original);
                } catch {
                    // fall through to existing error flow
                }
            }

            if (error.response?.status === 400) {
                if (
                    (error.response?.data as Record<string, any>).errors?.[0].code === 'TwoFactorAuthRequiredException'
                ) {
                    if (!window.location.pathname.startsWith('/account')) {
                        history.replace('/account', { twoFactorRedirect: true });
                    }
                }
            }
            throw error;
        }
    );
};
