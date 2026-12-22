// Runs in each web frame. No network access, native bridge or persistent page data.
(() => {
    "use strict";
    if (location.protocol !== "https:" && location.protocol !== "http:") return;
    const youtube = /(^|\.)youtube(?:-nocookie)?\.com\.?$/i.test(location.hostname);
    const selectors = [
        "ins.adsbygoogle", "amp-ad", "amp-embed[type='taboola']",
        "[data-ad-slot]", "[data-ad-client]", "[data-ad-unit]", "[data-advertisement]",
        "[id^='div-gpt-ad-']", "[id^='google_ads_iframe_']", "[id^='google_ads_frame']",
        "[id^='taboola-']", "[id^='outbrain_widget_']", ".OUTBRAIN", ".trc_rbox_container",
        ".ad-banner", ".ad-container", ".ad-wrapper", ".ad-unit", ".ad-slot", ".ad-placement",
        ".adsbygoogle", ".advertisement", ".advertisement-container", ".sponsored-ad",
        ".sticky-ad", ".sticky-ads", ".display-ad", ".banner-ad", ".video-ad-overlay",
        "#ad-banner", "#ad-container", "#ad-wrapper", "#ad-slot", "#advertisement",
        "iframe[title='Advertisement' i]", "iframe[id^='aswift_']", "iframe[id^='ad_iframe']",
        ".vjs-overlay-ad", ".jw-ad-overlay", ".ima-non-linear-ad-container"
    ];
    if (youtube) {
        selectors.push(
            "ytd-ad-slot-renderer", "ytd-in-feed-ad-layout-renderer", "ytd-display-ad-renderer",
            "ytd-promoted-video-renderer", "ytd-promoted-sparkles-web-renderer",
            "ytd-banner-promo-renderer", "ytd-video-masthead-ad-v3-renderer", "ytd-companion-slot-renderer",
            "ytm-promoted-sparkles-web-renderer", "ytm-companion-ad-renderer", "ytm-ad-slot-renderer",
            "ytm-promoted-video-renderer", "yt-ad-slot-renderer", "#player-ads", "#masthead-ad",
            ".ytp-ad-overlay-container", ".ytp-ad-image-overlay", ".ytp-ad-player-overlay-flyout-cta"
        );
        if (CSS.supports("selector(:has(*))")) {
            selectors.push("ytd-rich-item-renderer:has(ytd-ad-slot-renderer)",
                           "ytm-rich-item-renderer:has(ytm-ad-slot-renderer)");
        }
    }
    // A single stylesheet also covers slots inserted later by client-side navigation.
    const css = selectors.join(",\n") + "{display:none!important; visibility:hidden!important}";
    if ("adoptedStyleSheets" in document && typeof CSSStyleSheet.prototype.replaceSync === "function") {
        const sheet = new CSSStyleSheet();
        sheet.replaceSync(css);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    } else {
        const addStyle = () => {
            const style = document.createElement("style");
            style.textContent = css;
            (document.head || document.documentElement).appendChild(style);
        };
        if (document.documentElement) addStyle();
        else document.addEventListener("DOMContentLoaded", addStyle, {once: true});
    }

    const lastCheck = new WeakMap();
    const clicked = new WeakMap();
    const advanced = new WeakMap();
    const skipSelector = [
        "button.ytp-skip-ad-button", "button.ytp-ad-skip-button",
        "button.ytp-ad-skip-button-modern", ".ytp-ad-skip-button-slot button",
        ".ytp-skip-ad-button[role='button']", ".ytp-ad-skip-button[role='button']"
    ].join(",");
    function visible(element) {
        if (!element || !element.getClientRects().length) return false;
        const style = getComputedStyle(element);
        return style.visibility === "visible" && style.opacity !== "0";
    }

    function checkVideo(event) {
        const video = event.target;
        if (!(video instanceof HTMLVideoElement)) return;
        const now = performance.now();
        if (event.type === "timeupdate" && now - lastCheck.get(video) < 350) return;
        lastCheck.set(video, now);
        if (event.type === "loadedmetadata") {
            advanced.delete(video);
            clicked.delete(video);
        }
        const player = youtube && video.closest(".html5-video-player.ad-showing, #movie_player.ad-showing");
        if (player) {
            const skip = player.querySelector(skipSelector);
            if (skip && !skip.disabled && !skip.closest("a, form, [aria-disabled='true'], [aria-hidden='true']") &&
                    clicked.get(video) !== skip && visible(skip)) {
                clicked.set(video, skip);
                skip.click();
                return;
            }
            // Never seek a normal content video just because an ad overlay is present.
            if (!visible(player.querySelector(".ytp-ad-preview-container, .ytp-ad-preview-text, .ytp-ad-duration-remaining"))) return;
        } else {
            clicked.delete(video);
            if (!video.matches(
                ".ima-ad-container video, .vjs-ad-playing video.vjs-tech, .jw-flag-ads video.jw-video, video[data-ad-video='true']"
            )) return;
        }

        // Only advance short, separately seekable ad clips. Leave live streams, partial
        // timelines and multiplexed content alone. Never modify volume or playback rate.
        const end = video.duration;
        if (!(end > 1 && end <= 180) || video.paused || video.seeking || video.ended ||
                video.currentTime >= end - 0.3 || advanced.get(video) === video.currentSrc) return;
        const ranges = video.seekable;
        if (ranges.length !== 1 || ranges.start(0) > 0.1 || ranges.end(0) < end - 0.1) return;
        try {
            video.currentTime = end - 0.1;
            advanced.set(video, video.currentSrc);
        } catch (_) { /* Player replaced the media during navigation. */ }
    }
    for (const type of ["playing", "timeupdate", "loadedmetadata"]) {
        document.addEventListener(type, checkVideo, true);
    }
})();
