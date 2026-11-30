/**
 * Policy texts, in plain language. Edit here; each page renders these sections.
 *
 * IMPORTANT FOR THE OWNER: these drafts describe how the website actually works
 * today. They are not legal advice. Have them reviewed by a qualified adviser
 * (Indian data protection, consumer and e-commerce rules) before public launch,
 * then set REVIEWED to true and update UPDATED.
 *
 * "{store}", "{email}", "{phone}", "{address}" are replaced with the business
 * settings from the staff console.
 */
export const POLICIES_REVIEWED = false;
export const POLICIES_UPDATED = "30 November 2026";

export type PolicySection = { heading: string; paragraphs: string[] };
export type Policy = { title: string; description: string; intro: string; sections: PolicySection[] };

export const PRIVACY: Policy = {
  title: "Privacy policy",
  description: "What personal information {store} collects through this website, why, how long it is kept and how to ask for it to be deleted.",
  intro: "We collect as little as we can, only to answer your enquiries. We do not sell your information.",
  sections: [
    {
      heading: "What we collect",
      paragraphs: [
        "When you send an enquiry by form: your name, the email address and/or phone number you give us, your city if you add it, your message, and the sarees and quantities in your enquiry. For wholesale enquiries, your business name.",
        "When you start a WhatsApp enquiry: the sarees in your list and an enquiry reference. Your contact details are not put in the WhatsApp link; WhatsApp shares your number with us only when you send the message.",
        "When you subscribe to our newsletter: your email address.",
        "Your wishlist and enquiry basket are stored only in your browser on this device, not on our servers, unless you sign in to an account where that feature is offered.",
        "Our servers keep short technical logs (such as IP address and pages requested) to keep the site secure and working.",
      ],
    },
    {
      heading: "Why we use it",
      paragraphs: [
        "To reply to your enquiry, confirm availability, send a quotation and arrange a purchase you ask for.",
        "To send the newsletter you subscribed to. You can unsubscribe at any time by asking us.",
        "To prevent spam and abuse of the website.",
      ],
    },
    {
      heading: "Who we share it with",
      paragraphs: [
        "We do not sell or rent your information. It is seen only by our staff who handle enquiries.",
        "Our hosting, email and sign-in providers process data on our behalf to run the website. If you contact us on WhatsApp, WhatsApp's own privacy policy applies to that conversation.",
        "We may disclose information if the law requires it.",
      ],
    },
    {
      heading: "How long we keep it",
      paragraphs: [
        "Enquiries are kept while we are discussing them and for a reasonable period afterwards for our business records, unless you ask us to delete them earlier and we are not required to keep them.",
      ],
    },
    {
      heading: "Your choices",
      paragraphs: [
        "You can ask to see, correct or delete the personal information we hold about you, or to stop receiving the newsletter. Write to {email} or call {phone}.",
        "This website does not use advertising or tracking cookies.",
      ],
    },
    {
      heading: "Contact",
      paragraphs: ["{store}, {address}. Email: {email}. Phone: {phone}."],
    },
  ],
};

export const TERMS: Policy = {
  title: "Terms of use",
  description: "The terms for using the {store} website: product information, prices, enquiries and quotations.",
  intro: "By using this website you agree to these terms. They are written to be read, so please do.",
  sections: [
    {
      heading: "The website is a catalogue, not a shop checkout",
      paragraphs: [
        "You cannot buy or pay on this website. You send an enquiry, and a purchase happens only when you and our team agree on the saree, price, delivery and payment directly.",
      ],
    },
    {
      heading: "Product information",
      paragraphs: [
        "We photograph and describe every saree carefully and a person checks each listing before it is published. Handwoven sarees vary, and colours look different on different screens, so small differences from the photos are normal.",
        "Photos marked AI are generated previews and are always shown after real photographs. If a preview and a photo disagree, trust the photo.",
        "We name a weaving region or weaver only after we have verified it.",
      ],
    },
    {
      heading: "Prices",
      paragraphs: [
        "Prices are shown in Indian rupees and may change. The price that applies is the one we confirm to you when you buy. Wholesale prices are quoted privately for your quantities; a quotation is valid until the date stated on it and is not an order.",
      ],
    },
    {
      heading: "Using the site fairly",
      paragraphs: [
        "Please do not misuse the website, send spam through our forms, or copy our photographs and text for commercial use without permission.",
      ],
    },
    {
      heading: "Changes",
      paragraphs: ["We may update these terms. The date at the top shows when they last changed. Questions: {email}."],
    },
  ],
};

export const ENQUIRY_POLICY: Policy = {
  title: "Enquiries and availability",
  description: "How enquiries work at {store}, what availability labels mean, and why stock is confirmed by a person.",
  intro: "Many of our sarees are one of a kind and some are woven to order, so we confirm availability with you personally.",
  sections: [
    {
      heading: "Availability labels",
      paragraphs: [
        "\"Ready to ship\" means our records show the saree in stock. \"Limited availability\" means only a few pieces remain. \"Woven to order\" means it is made after you confirm, which takes time. \"Sold out\" means it is not available now.",
        "Stock also sells in our shop and to wholesale buyers, so the website can be a little behind. A saree is reserved for you only when our team confirms it to you.",
      ],
    },
    {
      heading: "Sending an enquiry",
      paragraphs: [
        "Every enquiry gets a reference number. Opening WhatsApp from our site does not send a message by itself; please press send in WhatsApp so we receive it.",
        "We aim to reply within one working day.",
      ],
    },
    {
      heading: "Wholesale",
      paragraphs: [
        "Wholesale enquiries receive a private quotation for the quantities you ask for. A quotation is not an order and does not reserve stock until you confirm with us.",
      ],
    },
  ],
};
