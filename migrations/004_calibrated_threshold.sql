-- Confidence scores are now calibrated on the validation split, so 0.45 no longer means what it did.
-- 0.55 is the lowest gate where at least 85% of auto-routed validation tickets get the right category.
-- Only a threshold that an admin never changed moves.
UPDATE routing_settings SET threshold = 0.55, revision = revision + 1 WHERE id = 1 AND threshold = 0.45;
