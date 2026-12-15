// Loads MediaPipe Tasks Vision (Apache-2.0) from jsDelivr and wraps the two models we use.
// Everything runs on the device; no video leaves the phone.

import { FilesetResolver, ObjectDetector, PoseLandmarker } from 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs';
import { TRACK_DEFAULTS } from './tracks.js';

const WASM_URL = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm';
const POSE_MODEL = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task';
const OBJECT_MODEL = 'https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite';
const BAG_LABELS = ['handbag', 'backpack', 'suitcase'];

/**
 * @typedef {import('./rules.js').Landmark} Landmark
 * @typedef {import('./rules.js').Rect} Rect
 * @typedef {{ detectPoses: (video: HTMLVideoElement, ts: number) => Landmark[][],
 *             detectBags: (video: HTMLVideoElement, ts: number) => Rect[] }} Vision
 * @typedef {{originX:number, originY:number, width:number, height:number}} Box
 * @typedef {{boundingBox?: Box}} Detection
 */

/** @param {'GPU'|'CPU'} delegate */
async function createModels(delegate) {
  const files = await FilesetResolver.forVisionTasks(WASM_URL);
  const pose = await PoseLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: POSE_MODEL, delegate },
    runningMode: 'VIDEO',
    numPoses: TRACK_DEFAULTS.maxPeople,
  });
  const objects = await ObjectDetector.createFromOptions(files, {
    baseOptions: { modelAssetPath: OBJECT_MODEL, delegate },
    runningMode: 'VIDEO',
    scoreThreshold: 0.35,
    categoryAllowlist: BAG_LABELS,
  });
  return { pose, objects };
}

/** @returns {Promise<Vision>} */
export async function loadVision() {
  let models;
  try {
    models = await createModels('GPU');
  } catch {
    models = await createModels('CPU'); // some phones have no WebGL2 GPU delegate
  }
  const { pose, objects } = models;
  // A model's first run prepares it for the GPU and can take seconds. Do that now on an empty picture, or the
  // start of a video file is lost (and the bag model would freeze the page at the first picked item).
  const blank = document.createElement('canvas');
  blank.width = blank.height = 64;
  blank.getContext('2d')?.fillRect(0, 0, 64, 64);
  try {
    pose.detectForVideo(blank, performance.now());
    objects.detectForVideo(blank, performance.now());
  } catch {
    // a model that fails here fails on real frames too, and main.js reports that
  }

  return {
    detectPoses(video, ts) {
      const result = pose.detectForVideo(video, ts);
      return result.landmarks;
    },
    detectBags(video, ts) {
      const w = video.videoWidth;
      const h = video.videoHeight;
      /** @type {{detections: Detection[]}} */
      const result = objects.detectForVideo(video, ts);
      return result.detections
        .map((d) => d.boundingBox)
        .filter(/** @returns {b is Box} */ (b) => b !== undefined)
        .map((b) => {
          const padX = b.width * 0.1;
          const padY = b.height * 0.1;
          return { x1: (b.originX - padX) / w, y1: (b.originY - padY) / h, x2: (b.originX + b.width + padX) / w, y2: (b.originY + b.height + padY) / h };
        });
    },
  };
}
