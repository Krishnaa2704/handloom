# Reverse engineering: indianhandloomsandtextile.com

**Studied:** 29 November 2026, with Playwright at 1440×900 (desktop) and Pixel 5 (mobile), plus the page source.
**Scope:** homepage, the "shop" collection page and one product page. `bhavanahandlooms.in` has **not** been studied yet.
**Rule:** we reuse structure, interaction patterns and ideas only. No code, images, logos, text or branding are copied.
The showroom backdrop and mannequin photos on that site are their own assets; our version is drawn from scratch and shows our own products.

## 1. Platform

- Shopify theme with custom sections (`iht_luxury_carousel_hero`, `iht_video_carousel`) and Swiper sliders.
- Images served from Shopify's CDN at several widths (`srcset`), lazy-loaded below the fold.
- Third-party scripts: Google Tag Manager, Facebook, a reviews widget, a toast bar, a WhatsApp widget.
- No WebGL or `<canvas>`: the "3D" look is CSS plus photography.

## 2. The 3D showroom hero (how it actually works)

| Part | Implementation |
|---|---|
| Room | One full-screen **background photo** of a boutique (arches, racks, chandelier, marble floor, maroon back wall). A separate portrait image is used under 768 px. |
| Mannequins | Transparent **cut-out PNGs** of outfits on mannequins (5 items), each standing on a pedestal that is part of the background. |
| Depth | A horizontal CSS grid track. Classes per item: `is-active` → `scale(1.22)` at the front; `is-adjacent` → `translateY(-8%) scale(0.92)` + drop shadow (further back, higher on a "U-arc"); `is-outer` → `translateY(-28%) scale(0.68)`, opacity 0. Items overlap with negative margins. 680 ms cubic-bezier transitions. |
| Motion | Autoplay every **4 s** ("changes at the start"), pauses on hover, resumes on leave. Arrow buttons (glass circles with gold border), swipe/drag with a 50 px threshold, keyboard ←/→. |
| Mobile | One mannequin, full height, same arrows; portrait backdrop with chandelier. |
| Height | `100dvh`: the hero fills the first screen. |

**Takeaway for us:** the effect comes from depth scaling, a fixed stage and a rich backdrop, not from 3D rendering.
We can build an original equivalent: a CSS-3D room (perspective floor, back wall, arches) drawn in SVG/CSS, with *our*
approved saree photos standing on pedestals, and the room's lighting tinted to each saree's colour as it rotates.

## 3. Header

- Desktop: logo block on the left; floating **pill groups** over the hero: "Category ▾" (mega list), "Home / Shop / About / Contact", and an icon pill (search, account, wishlist, cart). Pills are semi-transparent maroon with blur.
- On inner pages the header becomes a solid maroon bar with the same items.
- Mobile: hamburger, centred logo, search and cart icons.
- Floating WhatsApp button bottom-right on every page; back-to-top button.

## 4. Homepage structure (top to bottom)

1. 3D showroom hero (100dvh).
2. Scrolling promotion strip (paisley motif).
3. **Shop by category**: arch-framed category images in a slider with "1/6" pager.
4. Full-width promo banner with headline, subline and "Explore collection".
5. **New arrivals**: 4-up product cards, "View all".
6. Story band on maroon: "From loom to you" + photo + "Our story".
7. **Our finest collections** with an inline dropdown to switch the list (Best sellers / …), 4-up grid, "View all".
8. "Collection stories": vertical video reels carousel.
9. Testimonials carousel.
10. Trust strip (shipping, payment, offers, replacement).
11. Paisley border + maroon footer (help, discover, quick links, store, social).

## 5. Listing and product pages

- Collection: product grid (~192 cards on one page, no visible pagination), Shopify sort options (featured, best selling, A–Z, price, date). No visible filters on the shop collection.
- Product page: thumbnail rail + main image with zoom, SKU as title, price with strike-through and "SAVE ₹760", stock bar ("Only 4 left – Hurry!"), "27 people are viewing this right now", size guide, size chips (sold-out sizes marked), quantity stepper, Add to cart, Buy it now, estimated delivery, free shipping line, accordions (details, shipping, returns), share and wishlist icons, "You might also like".

## 6. Strengths to adopt

- A first screen that feels like walking into the shop, with products immediately visible.
- Floating, compact navigation that doesn't hide the products.
- Arch-framed category tiles; ornamental dividers (lotus/paisley) between sections.
- Maroon / ivory / gold palette suits handloom and matches our master plan's design defaults.
- Clear section rhythm: category → new arrivals → story → curated collection → social proof → trust → footer.
- WhatsApp always one tap away.

## 7. Weaknesses to avoid

| Weakness | Our approach |
|---|---|
| Sections are invisible until scrolled into view (blank for crawlers, slow devices, screenshots) | Content renders server-side and visible; motion only enhances |
| "27 people are viewing this right now" (unverifiable pressure) | Never show unverifiable claims |
| "Only 4 left": exact stock | Master plan: availability states only ("Limited availability") |
| Product names are SKUs (`IHT1254`) | Descriptive names; SKU shown separately |
| Internal collection name in breadcrumb ("Cart Subtotal Trigger") | Breadcrumbs from public names only |
| ~192 products on one page | Server-side pagination (already built) |
| Sold-out items shown in "Best sellers" | Admin-configurable sold-out policy (backlog) |
| Heavy third-party scripts | No trackers without consent |
| Hero autoplay never respects reduced motion | Autoplay off with `prefers-reduced-motion` |
| Stray age-confirmation modal in the markup | No unnecessary modals |

## 8. What we are building from this (this branch)

- **Original 3D showroom hero**: CSS-perspective room (back wall with arch, side arches, marble floor, pedestals) drawn in code; approved product photos on pedestals in a depth carousel (centre large, neighbours raised and smaller); autoplay 4 s with pause on hover/focus, swipe, arrows, keyboard; the wall and lighting **change theme to each saree's colour** at every turn; one item on mobile; static and fully readable with reduced motion.
- **Floating pill header** over the hero on the homepage; solid header elsewhere.
- **Homepage order** adapted to our problem statement: hero → trust strip → What's New → shop by weave (arches) → Recently updated photos → wholesale banner → story band → curated tabs (featured / wedding / by price) → how buying works → footer.
- **Palette** moves to ivory, maroon and muted gold.

Not built (needs data we don't have, and the master plan forbids fakes): testimonials, video reels (Phase 7 CMS), "people viewing" counters.
