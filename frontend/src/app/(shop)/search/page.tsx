import { redirect } from "next/navigation";

export default async function SearchPage(props: PageProps<"/search">) {
  const { q } = await props.searchParams;
  redirect(typeof q === "string" && q ? `/sarees?q=${encodeURIComponent(q)}` : "/sarees");
}
