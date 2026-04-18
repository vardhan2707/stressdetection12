import express from "express";
import multer from "multer";

import {
  authFitbit,
  callbackFitbit,
  getFitbitData,
  authGoogleFit,
  callbackGoogleFit,
  getGoogleFitData,
  getWearableData,
  getHybridData,
  uploadCsvFallback,
  predictStress,
  connectionStatus,
  disconnectGoogleFit,
  getHeartRateOnly,
} from "../controllers/wearableController.js";

const router = express.Router();
const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 5 * 1024 * 1024 } });

// Fitbit OAuth
router.get("/auth/fitbit", authFitbit);
router.get("/callback/fitbit", callbackFitbit);
router.get("/api/fitbit-data", getFitbitData);

// Google Fit OAuth (spec: /authorize + /callback)
router.get("/authorize", authGoogleFit);
router.get("/callback", callbackGoogleFit);
// Legacy aliases
router.get("/auth/google-fit", authGoogleFit);
router.get("/callback/google-fit", callbackGoogleFit);

router.get("/api/google-fit-data", getGoogleFitData);
router.get("/api/wearable-data", getWearableData);

// Smartwatch connection flow
router.get("/connection-status", connectionStatus);
router.get("/disconnect", disconnectGoogleFit);
router.post("/disconnect", disconnectGoogleFit);
router.get("/get-heart-rate", getHeartRateOnly);

// Hybrid endpoint (explicit mode: smartwatch vs simulator)
router.get("/get-data", getHybridData);

// CSV fallback (NoiseFit export)
router.post("/api/csv-data", upload.single("file"), uploadCsvFallback);

// Stress prediction (rule-based module requested)
router.post("/api/predict-stress", predictStress);

export default router;

