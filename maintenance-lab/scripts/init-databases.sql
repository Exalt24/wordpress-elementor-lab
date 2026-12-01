-- One database server, three sites: the hub that runs MainWP Dashboard and two managed sites that run the MainWP Child plugin.
CREATE DATABASE IF NOT EXISTS wp_hub CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS wp_a CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS wp_b CHARACTER SET utf8mb4;
GRANT ALL PRIVILEGES ON wp_hub.* TO 'wp'@'%';
GRANT ALL PRIVILEGES ON wp_a.* TO 'wp'@'%';
GRANT ALL PRIVILEGES ON wp_b.* TO 'wp'@'%';
FLUSH PRIVILEGES;
