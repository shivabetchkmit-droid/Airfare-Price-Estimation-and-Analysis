-- ============================================================================
-- AeroX / SkyRelay P2P Air Courier - Normalized MySQL Database Schema (3NF)
-- ============================================================================
-- Relationships:
--   carriers (1) ───< (N) carrier_listings   [fk_listing_carrier]
--   cities   (1) ───< (N) carrier_listings   [fk_listing_source_city, fk_listing_dest_city]
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `parcel_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE `parcel_db`;

-- 1. Parent Table: Unique flight travelers offering baggage space
CREATE TABLE IF NOT EXISTS `carriers` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `name` VARCHAR(100) NOT NULL,
    `phone` VARCHAR(10) NOT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_carrier_phone` (`phone`),
    CONSTRAINT `chk_carrier_phone_len` CHECK (CHAR_LENGTH(`phone`) = 10)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 2. Lookup Table: Normalized city master list (seeded from route_support.py)
CREATE TABLE IF NOT EXISTS `cities` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `name` VARCHAR(100) NOT NULL,
    `latitude` DECIMAL(8, 4) NULL,
    `longitude` DECIMAL(8, 4) NULL,
    `is_ml_supported` TINYINT(1) NOT NULL DEFAULT 0,
    UNIQUE KEY `uq_city_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 3. Child Table: Flight parcel carrier listings linked via Foreign Keys
CREATE TABLE IF NOT EXISTS `carrier_listings` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `carrier_id` INT NOT NULL,
    `source_city_id` INT NOT NULL,
    `destination_city_id` INT NOT NULL,
    `travel_date` DATE NOT NULL,
    `airline` VARCHAR(100) DEFAULT 'N/A',
    `flight` VARCHAR(50) DEFAULT 'N/A',
    `max_weight` VARCHAR(50) DEFAULT '2 kg',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `fk_listing_carrier` FOREIGN KEY (`carrier_id`)
        REFERENCES `carriers`(`id`) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_listing_source_city` FOREIGN KEY (`source_city_id`)
        REFERENCES `cities`(`id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_listing_dest_city` FOREIGN KEY (`destination_city_id`)
        REFERENCES `cities`(`id`) ON DELETE RESTRICT,
    CONSTRAINT `chk_diff_cities` CHECK (`source_city_id` <> `destination_city_id`),
    UNIQUE KEY `uq_carrier_trip` (`carrier_id`, `source_city_id`, `destination_city_id`, `travel_date`, `flight`),
    INDEX `idx_route_date` (`source_city_id`, `destination_city_id`, `travel_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Sample JOIN query used by /find-carriers and /my-listings
-- SELECT
--     cl.id, c.name, c.phone,
--     sc.name AS source_city, dc.name AS destination_city,
--     cl.travel_date, cl.airline, cl.flight, cl.max_weight, cl.created_at
-- FROM carrier_listings cl
-- INNER JOIN carriers c ON cl.carrier_id = c.id
-- INNER JOIN cities sc ON cl.source_city_id = sc.id
-- INNER JOIN cities dc ON cl.destination_city_id = dc.id
-- WHERE cl.travel_date >= CURDATE()
-- ORDER BY cl.id DESC;
