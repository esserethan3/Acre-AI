-- RRC oil and gas district for every Texas county.
--
-- Source: Railroad Commission of Texas, "Oil & Gas Counties & Districts"
-- (rrc.state.tx.us/about-us/locations/oil-gas-counties-districts/). The RRC's
-- own list is the authority: nothing in the well GIS layers or in
-- rrc_api_master.csv carries a district, and output/poc_analysis's file covers
-- only 176 counties.
--
-- Districts are 01-06, 7B, 7C, 08, 8A, 09, 10 -- note they are text, not
-- numbers, and that 7B sorts before 7C but neither is an integer.
--
-- Matching is on the name with every non-letter removed, so "De Witt" and
-- "DeWitt", "La Salle" and "LaSalle" cannot miss each other.

\set ON_ERROR_STOP on

ALTER TABLE county ADD COLUMN IF NOT EXISTS district text;

CREATE TEMP TABLE _d(name text, district text);
INSERT INTO _d(name, district) VALUES
('Anderson','06'),('Andrews','08'),('Angelina','06'),('Aransas','04'),
('Archer','09'),('Armstrong','10'),('Atascosa','01'),('Austin','03'),
('Bailey','8A'),('Bandera','01'),('Bastrop','01'),('Baylor','09'),
('Bee','02'),('Bell','01'),('Bexar','01'),('Blanco','01'),
('Borden','8A'),('Bosque','05'),('Bowie','06'),('Brazoria','03'),
('Brazos','03'),('Brewster','08'),('Briscoe','10'),('Brooks','04'),
('Brown','7B'),('Burleson','03'),('Burnet','01'),('Caldwell','01'),
('Calhoun','02'),('Callahan','7B'),('Cameron','04'),('Camp','06'),
('Carson','10'),('Cass','06'),('Castro','10'),('Chambers','03'),
('Cherokee','06'),('Childress','10'),('Clay','09'),('Cochran','8A'),
('Coke','7C'),('Coleman','7B'),('Collin','05'),('Collingsworth','10'),
('Colorado','03'),('Comal','01'),('Comanche','7B'),('Concho','7C'),
('Cooke','09'),('Coryell','7B'),('Cottle','8A'),('Crane','08'),
('Crockett','7C'),('Crosby','8A'),('Culberson','08'),('Dallam','10'),
('Dallas','05'),('Dawson','8A'),('Deaf Smith','10'),('Delta','05'),
('Denton','09'),('DeWitt','02'),('Dickens','8A'),('Dimmit','01'),
('Donley','10'),('Duval','04'),('Eastland','7B'),('Ector','08'),
('Edwards','01'),('Ellis','05'),('El Paso','08'),('Erath','7B'),
('Falls','05'),('Fannin','05'),('Fayette','03'),('Fisher','7B'),
('Floyd','8A'),('Foard','09'),('Fort Bend','03'),('Franklin','06'),
('Freestone','05'),('Frio','01'),('Gaines','8A'),('Galveston','03'),
('Garza','8A'),('Gillespie','01'),('Glasscock','08'),('Goliad','02'),
('Gonzales','01'),('Gray','10'),('Grayson','09'),('Gregg','06'),
('Grimes','03'),('Guadalupe','01'),('Hale','8A'),('Hall','10'),
('Hamilton','7B'),('Hansford','10'),('Hardeman','09'),('Hardin','03'),
('Harris','03'),('Harrison','06'),('Hartley','10'),('Haskell','7B'),
('Hays','01'),('Hemphill','10'),('Henderson','05'),('Hidalgo','04'),
('Hill','05'),('Hockley','8A'),('Hood','7B'),('Hopkins','05'),
('Houston','06'),('Howard','08'),('Hudspeth','08'),('Hunt','05'),
('Hutchinson','10'),('Irion','7C'),('Jack','09'),('Jackson','02'),
('Jasper','03'),('Jeff Davis','08'),('Jefferson','03'),('Jim Hogg','04'),
('Jim Wells','04'),('Johnson','05'),('Jones','7B'),('Karnes','02'),
('Kaufman','05'),('Kendall','01'),('Kenedy','04'),('Kent','8A'),
('Kerr','01'),('Kimble','7C'),('King','8A'),('Kinney','01'),
('Kleberg','04'),('Knox','09'),('Lamar','05'),('Lamb','8A'),
('Lampasas','7B'),('La Salle','01'),('Lavaca','02'),('Lee','03'),
('Leon','05'),('Liberty','03'),('Limestone','05'),('Lipscomb','10'),
('Live Oak','02'),('Llano','01'),('Loving','08'),('Lubbock','8A'),
('Lynn','8A'),('McCulloch','7C'),('McLennan','05'),('McMullen','01'),
('Madison','03'),('Marion','06'),('Martin','08'),('Mason','01'),
('Matagorda','03'),('Maverick','01'),('Medina','01'),('Menard','7C'),
('Midland','08'),('Milam','01'),('Mills','7B'),('Mitchell','08'),
('Montague','09'),('Montgomery','03'),('Moore','10'),('Morris','06'),
('Motley','8A'),('Nacogdoches','06'),('Navarro','05'),('Newton','03'),
('Nolan','7B'),('Nueces','04'),('Ochiltree','10'),('Oldham','10'),
('Orange','03'),('Palo Pinto','7B'),('Panola','06'),('Parker','7B'),
('Parmer','10'),('Pecos','08'),('Polk','03'),('Potter','10'),
('Presidio','08'),('Rains','05'),('Randall','10'),('Reagan','7C'),
('Real','01'),('Red River','06'),('Reeves','08'),('Refugio','02'),
('Roberts','10'),('Robertson','05'),('Rockwall','05'),('Runnels','7C'),
('Rusk','06'),('Sabine','06'),('San Augustine','06'),('San Jacinto','03'),
('San Patricio','04'),('San Saba','7B'),('Schleicher','7C'),('Scurry','8A'),
('Shackelford','7B'),('Shelby','06'),('Sherman','10'),('Smith','06'),
('Somervell','7B'),('Starr','04'),('Stephens','7B'),('Sterling','08'),
('Stonewall','7B'),('Sutton','7C'),('Swisher','10'),('Tarrant','05'),
('Taylor','7B'),('Terrell','7C'),('Terry','8A'),('Throckmorton','7B'),
('Titus','06'),('Tom Green','7C'),('Travis','01'),('Trinity','03'),
('Tyler','03'),('Upshur','06'),('Upton','7C'),('Uvalde','01'),
('Val Verde','01'),('Van Zandt','05'),('Victoria','02'),('Walker','03'),
('Waller','03'),('Ward','08'),('Washington','03'),('Webb','04'),
('Wharton','03'),('Wheeler','10'),('Wichita','09'),('Wilbarger','09'),
('Willacy','04'),('Williamson','01'),('Wilson','01'),('Winkler','08'),
('Wise','09'),('Wood','06'),('Yoakum','8A'),('Young','09'),
('Zapata','04'),('Zavala','01');
UPDATE county c
SET    district = d.district
FROM   _d d
WHERE  regexp_replace(upper(c.name), '[^A-Z]', '', 'g')
     = regexp_replace(upper(d.name), '[^A-Z]', '', 'g');

DROP TABLE _d;

CREATE INDEX IF NOT EXISTS county_district_idx ON county (district);

-- Anything unmatched is a real problem, not a rounding error.
SELECT count(*) FILTER (WHERE district IS NULL) AS without_district,
       count(DISTINCT district)                 AS districts,
       count(*)                                 AS counties
FROM   county;

SELECT district, count(*) AS counties,
       count(*) FILTER (WHERE is_loaded)       AS loaded,
       count(*) FILTER (WHERE has_mineral_roll) AS with_roll
FROM   county GROUP BY district ORDER BY district;

SELECT name FROM county WHERE district IS NULL ORDER BY name;
