-- Fix missing part_id column in Part table
USE digital_thread;

-- Check if column exists and add it if it doesn't
ALTER TABLE part ADD COLUMN IF NOT EXISTS part_id VARCHAR(64) AFTER id;
CREATE INDEX IF NOT EXISTS idx_part_id ON part(part_id);
