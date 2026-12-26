const LIMIT = 1024 * 1024; // the server's limit
const LONGEST_SIDE = 1600; // still easy to read

/** Phone photos run to several megabytes, so shrink them before uploading. */
export async function shrinkPhoto(file: File): Promise<File> {
  if (file.size <= LIMIT) return file;
  const image = await createImageBitmap(file);
  const scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.8));
  if (!blob) throw new Error('Could not read the photo');
  return new File([blob], 'receipt.jpg', { type: 'image/jpeg' });
}
