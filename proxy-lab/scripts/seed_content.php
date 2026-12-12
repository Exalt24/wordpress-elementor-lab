<?php
// LIFESPAN: permanent
// Run with: wp eval-file /seed/seed_content.php
// Makes 300 posts that each carry the same uploaded image and a link to the post before, then plants the faults a migration leaves behind:
// six posts whose image still names the old origin address (the fixable class), and two posts whose image file does not exist.
$count = 300;
$png = base64_decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==');
$up = wp_upload_bits('lab-image.png', null, $png);
if (!empty($up['error'])) { fwrite(STDERR, $up['error'] . "\n"); exit(1); }
$att = wp_insert_attachment(['post_mime_type' => 'image/png', 'post_title' => 'Lab image', 'post_status' => 'inherit'], $up['file']);
require_once ABSPATH . 'wp-admin/includes/image.php';
wp_update_attachment_metadata($att, wp_generate_attachment_metadata($att, $up['file']));
$img = wp_get_attachment_url($att);
$ids = [];
for ($i = 1; $i <= $count; $i++) {
    $prev = home_url('/lab-post-' . max(1, $i - 1) . '/');
    $ids[$i] = wp_insert_post([
        'post_title' => "Lab post $i", 'post_name' => "lab-post-$i", 'post_status' => 'publish',
        'post_content' => "<p>Post $i.</p><img src=\"$img\" alt=\"lab image\"><p><a href=\"$prev\">previous post</a></p>",
    ]);
}
$old = 'http://127.0.0.1:8090/blog';
foreach ([10, 20, 30, 40, 50, 60] as $k) {
    wp_update_post(['ID' => $ids[$k], 'post_content' => "<p>Migrated post $k.</p><img src=\"" . str_replace(home_url(), $old, $img) . "\" alt=\"old address\">"]);
}
foreach ([70, 80] as $k) {
    wp_update_post(['ID' => $ids[$k], 'post_content' => "<p>Post $k.</p><img src=\"" . home_url("/wp-content/uploads/missing-$k.png") . "\" alt=\"missing file\">"]);
}
echo "seeded $count posts, image $img\n";
