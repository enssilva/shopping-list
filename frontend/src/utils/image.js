async function loadImageSource(file) {
  if (typeof createImageBitmap === 'function') {
    return createImageBitmap(file)
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      resolve(img)
    }
    img.onerror = (err) => {
      URL.revokeObjectURL(url)
      reject(err)
    }
    img.src = url
  })
}

/**
 * Resizes and compresses an image file to JPEG on the client side before upload.
 * Falls back to returning the original file if compression fails.
 */
export async function compressImageFile(file, maxDimension = 1200, quality = 0.82) {
  if (!file) return file

  let source = null
  try {
    source = await loadImageSource(file)
    const srcWidth = source.width || source.naturalWidth
    const srcHeight = source.height || source.naturalHeight
    if (!srcWidth || !srcHeight) return file

    const scale = Math.min(1, maxDimension / Math.max(srcWidth, srcHeight))
    const targetW = Math.max(1, Math.round(srcWidth * scale))
    const targetH = Math.max(1, Math.round(srcHeight * scale))

    const canvas = document.createElement('canvas')
    canvas.width = targetW
    canvas.height = targetH

    const ctx = canvas.getContext('2d')
    if (!ctx) return file

    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, targetW, targetH)
    ctx.drawImage(source, 0, 0, targetW, targetH)

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
    if (!blob) return file

    return new File([blob], 'product.jpg', { type: 'image/jpeg' })
  } catch {
    return file
  } finally {
    if (source && typeof source.close === 'function') {
      source.close()
    }
  }
}
