import type { Metadata } from "next";

/** The wishlist lives in the visitor's browser: nothing here for search engines. */
export const metadata: Metadata = {
  title: "Wishlist and enquiry basket",
  robots: { index: false, follow: true },
};

export default function WishlistLayout({ children }: { children: React.ReactNode }) {
  return children;
}
