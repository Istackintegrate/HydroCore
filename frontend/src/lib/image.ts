/** Shrinks a chosen picture so it stays small, and returns it as a PNG data URL. */
export async function shrinkImage(file: File, maxChars = 140_000): Promise<string> {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) throw new Error("Choose a PNG, JPEG or WebP picture.");
  if (file.size > 8_000_000) throw new Error("That picture is too large. Choose one under 8 MB.");
  const bmp = await createImageBitmap(file);
  try {
    for (const max of [256, 192, 128]) {
      const scale = Math.min(1, max / Math.max(bmp.width, bmp.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(bmp.width * scale));
      c.height = Math.max(1, Math.round(bmp.height * scale));
      c.getContext("2d")?.drawImage(bmp, 0, 0, c.width, c.height);
      const url = c.toDataURL("image/png");
      if (url.length <= maxChars) return url;
    }
  } finally {
    bmp.close();
  }
  throw new Error("That picture is too detailed to shrink enough. Try a simpler version of your logo.");
}
