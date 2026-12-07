// Live phone camera as the video source.
/** @param {HTMLVideoElement} video */
export async function openCamera(video) {
  video.srcObject = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: 'environment', width: { ideal: 640 }, height: { ideal: 480 } },
    audio: false,
  });
  await video.play();
}

/** @param {unknown} err */
export const cameraError = (err) =>
  err instanceof DOMException && err.name === 'NotAllowedError'
    ? 'Камерын зөвшөөрөл өгөөгүй байна. Browser-ийн тохиргооноос зөвшөөрөөд дахин дарна уу.'
    : 'Камер нээж чадсангүй. Өөр апп камер ашиглаж байгаа эсэхийг шалгана уу.';
