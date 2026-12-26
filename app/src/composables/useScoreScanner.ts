import { ref } from 'vue';
import { compileJpegsToPdf, getJpegDimensions } from '../utils/jpegToPdf';
import { triggerHapticLight } from './useNativePlatform';

export interface ScannedPage {
  id: string;
  blob: Blob;
  previewUrl: string;
  width: number;
  height: number;
  rotation: number;
}

export function useScoreScanner() {
  const scannedPages = ref<ScannedPage[]>([]);
  const isCapturing = ref(false);
  const scannerError = ref<string | null>(null);

  /**
   * Take a photo of a page, or choose pictures
   */
  async function capturePhoto(source: 'camera' | 'photos' = 'camera'): Promise<boolean> {
    isCapturing.value = true;
    scannerError.value = null;

    try {
      return new Promise((resolve) => {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = 'image/jpeg,image/png,image/webp,image/*';
        if (source === 'camera') {
          input.capture = 'environment';
        } else {
          input.multiple = true;
        }
        input.onchange = async () => {
          if (input.files && input.files.length > 0) {
            for (let i = 0; i < input.files.length; i++) {
              await addBlob(input.files[i]);
            }
            triggerHapticLight();
            resolve(true);
          } else {
            resolve(false);
          }
        };
        input.oncancel = () => resolve(false);
        input.click();
      });
    } catch (err: any) {
      if (err.message !== 'User cancelled photos app') {
        scannerError.value = err.message || 'Failed to capture photo';
      }
      return false;
    } finally {
      isCapturing.value = false;
    }
  }

  /**
   * As JPEG and the right way up, which the pages of the PDF have to be. Leaves out where it was taken.
   */
  async function redraw(blob: Blob): Promise<Blob> {
    const picture = await createImageBitmap(blob);
    const canvas = new OffscreenCanvas(picture.width, picture.height);
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#ffffff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(picture, 0, 0);
    picture.close();
    return canvas.convertToBlob({ type: 'image/jpeg', quality: 0.95 });
  }

  /**
   * Add a raw image blob to the scan queue
   */
  async function addBlob(blob: Blob): Promise<void> {
    blob = await redraw(blob);
    const dims = await getJpegDimensions(blob);
    const previewUrl = URL.createObjectURL(blob);
    scannedPages.value.push({
      id: `page_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
      blob,
      previewUrl,
      width: dims.width,
      height: dims.height,
      rotation: 0,
    });
  }

  /**
   * Remove a scanned page
   */
  function removePage(index: number) {
    if (index >= 0 && index < scannedPages.value.length) {
      const page = scannedPages.value[index];
      URL.revokeObjectURL(page.previewUrl);
      scannedPages.value.splice(index, 1);
      triggerHapticLight();
    }
  }

  /**
   * Rotate a scanned page 90 degrees clockwise
   */
  async function rotatePage(index: number) {
    if (index < 0 || index >= scannedPages.value.length) return;
    const page = scannedPages.value[index];
    page.rotation = (page.rotation + 90) % 360;

    // Redraw rotated image onto a canvas to update blob
    const img = new Image();
    img.src = page.previewUrl;
    await new Promise((resolve) => {
      img.onload = resolve;
    });

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (page.rotation === 90 || page.rotation === 270) {
      canvas.width = img.height;
      canvas.height = img.width;
    } else {
      canvas.width = img.width;
      canvas.height = img.height;
    }

    ctx.translate(canvas.width / 2, canvas.height / 2);
    ctx.rotate((page.rotation * Math.PI) / 180);
    ctx.drawImage(img, -img.width / 2, -img.height / 2);

    const rotatedBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((b) => resolve(b), 'image/jpeg', 0.92)
    );

    if (rotatedBlob) {
      URL.revokeObjectURL(page.previewUrl);
      page.blob = rotatedBlob;
      page.previewUrl = URL.createObjectURL(rotatedBlob);
      page.width = canvas.width;
      page.height = canvas.height;
      page.rotation = 0;
      triggerHapticLight();
    }
  }

  /**
   * Clear all scanned pages
   */
  function clearPages() {
    scannedPages.value.forEach((p) => URL.revokeObjectURL(p.previewUrl));
    scannedPages.value = [];
    scannerError.value = null;
  }

  /**
   * Compile pages into one file (single JPEG if 1 page, multi-page PDF if >1)
   */
  async function generateUploadFile(scoreTitle: string = 'Scanned Score'): Promise<File | null> {
    if (scannedPages.value.length === 0) return null;

    const sanitizedTitle = scoreTitle.trim() || 'Scanned_Score';

    if (scannedPages.value.length === 1) {
      const page = scannedPages.value[0];
      return new File([page.blob], `${sanitizedTitle}.jpg`, { type: 'image/jpeg' });
    }

    // Multi-page: compile into standard PDF
    const blobs = scannedPages.value.map((p) => p.blob);
    const pdfBlob = await compileJpegsToPdf(blobs);
    return new File([pdfBlob], `${sanitizedTitle}.pdf`, { type: 'application/pdf' });
  }

  return {
    scannedPages,
    isCapturing,
    scannerError,
    capturePhoto,
    addBlob,
    removePage,
    rotatePage,
    clearPages,
    generateUploadFile,
  };
}
