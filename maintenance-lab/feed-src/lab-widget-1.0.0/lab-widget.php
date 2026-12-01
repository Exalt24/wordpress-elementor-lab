<?php
/**
 * Plugin Name: Lab Widget
 * Description: A small footer notice used to practise managed plugin updates. Lab only.
 * Version: 1.0.0
 */
if (!defined('ABSPATH')) {
    exit;
}

add_action('wp_footer', function () {
    echo '<p class="lab-widget">lab-widget 1.0.0 active</p>';
});

