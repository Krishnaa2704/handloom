export type Mode = "admin" | "worker";

export function endpoints(mode: Mode) {
  const base = mode === "admin" ? "/admin/products" : "/worker/submissions";
  const imageBase = mode === "admin" ? "/admin/images" : "/worker/images";
  return {
    list: base,
    create: base,
    one: (id: number) => `${base}/${id}`,
    action: (id: number, action: string) => `${base}/${id}/${action}`,
    upload: (id: number) => `${base}/${id}/images`,
    reorder: (id: number) => `${base}/${id}/images/order`,
    image: (imageId: number) => `${imageBase}/${imageId}`,
    assist: (id: number) => `${base}/${id}/assist`,
    editPage: (id: number) => (mode === "admin" ? `/admin/products/${id}` : `/admin/submissions/${id}`),
  };
}
