"use client";

import { useState } from "react";

import { mediaUrl } from "@/lib/api";
import type { ImagePublic } from "@/lib/types";

export function Gallery({ images, name }: { images: ImagePublic[]; name: string }) {
  const [i, setI] = useState(0);
  const current = images[i];
  if (!current) {
    return <div className="grid aspect-[3/4] place-items-center rounded-t-[40%_10%] bg-mist text-muted">Photos coming soon</div>;
  }
  return (
    <div className="flex flex-col-reverse gap-3 md:flex-row">
      <ul className="scrollbar-none flex gap-2 overflow-x-auto md:w-20 md:flex-col" aria-label="Photos">
        {images.map((img, n) => (
          <li key={img.id} className="shrink-0">
            <button
              type="button"
              onClick={() => setI(n)}
              aria-current={n === i}
              aria-label={img.is_ai ? `AI model preview ${n + 1}` : `Photo ${n + 1}`}
              className={`relative block h-24 w-18 overflow-hidden rounded-sm border-2 md:w-20 ${n === i ? "border-rani" : "border-transparent opacity-80 hover:opacity-100"}`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(img.thumb_url)!} alt="" className="h-full w-full object-cover" />
              {img.is_ai && <span className="absolute inset-x-0 bottom-0 bg-ink/85 text-center text-[10px] font-semibold text-white">AI</span>}
            </button>
          </li>
        ))}
      </ul>
      <figure className="relative flex-1">
        <div className="aspect-[3/4] overflow-hidden rounded-t-[40%_10%] rounded-b-sm bg-mist">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(current.url)!} alt={current.alt_text ?? name} className="h-full w-full object-cover" />
        </div>
        {current.is_ai && (
          <figcaption className="absolute inset-x-3 bottom-3 rounded-md bg-ink/90 px-4 py-2.5 text-sm text-white">
            <strong className="font-semibold">AI model preview.</strong> Generated from our photo of this saree to show how it drapes; not a photograph. The original photos show the true colour.
          </figcaption>
        )}
      </figure>
    </div>
  );
}
