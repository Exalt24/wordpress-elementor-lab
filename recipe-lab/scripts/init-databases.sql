-- The live database wp_live is made by MARIADB_DATABASE. The staging copy and a scratch database for the restore test are made here.
CREATE DATABASE IF NOT EXISTS wp_staging;
CREATE DATABASE IF NOT EXISTS wp_restore_test;
GRANT ALL PRIVILEGES ON wp_staging.* TO 'wp'@'%';
GRANT ALL PRIVILEGES ON wp_restore_test.* TO 'wp'@'%';
FLUSH PRIVILEGES;
