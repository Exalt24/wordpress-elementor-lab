<?php
/**
 * Plugin Name: Crumb and Co bakery page styles
 * Description: The few things of the Lovable bakery design that free Elementor has no control for: the card hover lift and image zoom, the hours table and the form fields. Everything else is set in the page data itself.
 */
if (!defined('ABSPATH')) {
    exit;
}

add_action('wp_head', function () {
    echo "<style id=\"crumb-bakery-style\">
html { scroll-behavior: smooth; }
.crumb-card { transition: transform .3s ease, box-shadow .3s ease; }
.crumb-card:hover { transform: translateY(-6px); box-shadow: 0 18px 36px rgba(80,50,20,.16) !important; }
.crumb-card .crumb-card-img img { display:block; width:100%; aspect-ratio: 4/3; object-fit: cover; transition: transform .7s ease; }
.crumb-card:hover .crumb-card-img img { transform: scale(1.1); }
.crumb-card .crumb-card-img { overflow: hidden; width: 100%; }
.crumb-hours { border: 1px solid #dfceb8; border-radius: 16px; background: #fffbf4; overflow: hidden; font-family: Inter, sans-serif; color: #3b2517; }
.crumb-hours-row { display: flex; justify-content: space-between; padding: 16px 20px; font-size: 15px; border-top: 1px solid #dfceb8; }
.crumb-hours-row:first-child { border-top: 0; }
.crumb-hours-row span:first-child { font-weight: 500; }
.crumb-hours-row span:last-child { color: #7b6350; }
.crumb-form label { display:block; font-family: Inter, sans-serif; font-size: 13px; font-weight: 500; color: #3b2517; margin-bottom: 14px; }
.crumb-form input[type=text], .crumb-form input[type=email], .crumb-form textarea { width: 100%; box-sizing: border-box; margin-top: 6px; padding: 10px 12px; border: 1px solid #dfceb8; border-radius: 10px; background: #fffbf4; font: 15px Inter, sans-serif; color: #3b2517; }
.crumb-form textarea { min-height: 110px; }
.crumb-form input[type=submit] { width: 100%; padding: 14px; border: 0; border-radius: 999px; background: #6f3f22; color: #fbf4e8; font: 500 15px Inter, sans-serif; cursor: pointer; }
.crumb-form input[type=submit]:hover { background: #59321a; }
.crumb-form .wpcf7-response-output { margin: 12px 0 0; font-family: Inter, sans-serif; font-size: 14px; }
body { background: #fbf4e8; }
.crumb-nav-link { margin-left: 32px; }
@media (max-width: 600px) { .crumb-nav-link { margin-left: 10px; font-size: 13px; } }
</style>\n";
});
