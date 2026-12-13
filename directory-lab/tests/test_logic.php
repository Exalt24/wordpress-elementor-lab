<?php
/**
 * Offline tests for the directory lab rules: pinned order, who may buy a featured slot, what an order does to a slot, and when a slot ends.
 * Plain PHP, no WordPress and no network.   php directory-lab/tests/test_logic.php
 * Every rule is checked on a good input and on a hostile or broken one.
 */
require __DIR__ . '/../mu-plugins/directory-lab/logic.php';

use function DirectoryLab\can_feature;
use function DirectoryLab\clamp_days;
use function DirectoryLab\clean_ids;
use function DirectoryLab\feature_active;
use function DirectoryLab\feature_until;
use function DirectoryLab\order_listing_ids;
use function DirectoryLab\pin_orderby;
use function DirectoryLab\status_action;

$failed = 0;
function check(string $name, bool $ok, string $detail = ''): void
{
    global $failed;
    echo ($ok ? 'PASS  ' : 'FAIL  ') . $name . ($ok ? '' : '   <- ' . $detail) . "\n";
    $failed += $ok ? 0 : 1;
}

// clean_ids
check('clean_ids: whole numbers kept in order', clean_ids([5, '7', 5, 9]) === [5, 7, 9]);
check('clean_ids: zero, negative and text dropped', clean_ids([0, -3, 'abc', '1; DROP TABLE x', 4]) === [4]);
check('clean_ids: floats and arrays dropped', clean_ids([2.5, [3], null, true, 8]) === [8]);
check('clean_ids: a single value is read as a list', clean_ids('12') === [12]);

// pin_orderby
$base = 'wp_postmeta.meta_value DESC, wp_posts.post_date DESC';
check('pin: pinned ids lead the order', pin_orderby($base, [3, 8]) === 'CASE WHEN wp_posts.ID IN (3,8) THEN 0 ELSE 1 END ASC, ' . $base);
check('pin: the order Directorist chose stays behind it', str_ends_with(pin_orderby($base, [3]), ', ' . $base));
check('pin: nothing pinned leaves the order alone', pin_orderby($base, []) === $base);
check('pin: an empty order becomes just the pin rule', pin_orderby('', [3]) === 'CASE WHEN wp_posts.ID IN (3) THEN 0 ELSE 1 END ASC');
check('pin: hostile ids never reach the SQL', strpos(pin_orderby($base, ['3) OR 1=1 --', 4]), 'OR') === false && strpos(pin_orderby($base, ['3) OR 1=1 --', 4]), '(4)') !== false);
check('pin: a hostile table name is refused', pin_orderby($base, [3], 'wp_posts; DROP TABLE x') === $base);
check('pin: repeated ids are listed once', pin_orderby('', [3, 3, '3']) === 'CASE WHEN wp_posts.ID IN (3) THEN 0 ELSE 1 END ASC');

// days and end time
check('days: a normal number is kept', clamp_days(30) === 30 && clamp_days('45') === 45);
check('days: zero and negative become one day', clamp_days(0) === 1 && clamp_days(-9) === 1);
check('days: more than a year is capped', clamp_days(5000) === 365);
check('days: unreadable falls back to thirty', clamp_days('soon') === 30 && clamp_days(null) === 30);
check('until: start plus the days', feature_until(1000, 2) === 1000 + 2 * 86400);
check('until: no real start gives no end time', feature_until(0, 30) === 0 && feature_until(-5, 30) === 0);
check('active: still ahead is live', feature_active(2000, 1999) === true);
check('active: the end second is over', feature_active(2000, 2000) === false);
check('active: no end time is not live', feature_active(0, 1) === false);

// who may buy
$mine = ['type' => 'at_biz_dir', 'status' => 'publish', 'author' => 7];
check('can_feature: the author of a published listing may', can_feature($mine, 7) === true);
check('can_feature: another user may not', can_feature($mine, 8) === false);
check('can_feature: a logged out visitor may not', can_feature($mine, 0) === false);
check('can_feature: a draft may not be featured', can_feature(['status' => 'draft'] + $mine, 7) === false);
check('can_feature: a page or product id may not be featured', can_feature(['type' => 'page'] + $mine, 7) === false);
check('can_feature: an empty record may not', can_feature([], 7) === false);
check('can_feature: a listing with no author is not claimed by a logged out visitor', can_feature(['author' => 0] + $mine, 0) === false);

// order lines
$lines = [['product_id' => 50, 'listing_id' => '12'], ['product_id' => 99, 'listing_id' => 13], ['product_id' => 50, 'listing_id' => 'x'], ['product_id' => 50, 'listing_id' => 12]];
check('order: only the featured product lines count, once each', order_listing_ids($lines, 50) === [12]);
check('order: no product set means nothing is featured', order_listing_ids($lines, 0) === [] && order_listing_ids([['product_id' => 0, 'listing_id' => 5]], 0) === []);
check('order: a line with no listing id adds nothing', order_listing_ids([['product_id' => 50]], 50) === []);

// status changes
check('status: on hold to processing gives the slot', status_action('on-hold', 'processing') === 'feature');
check('status: on hold to completed gives the slot', status_action('on-hold', 'completed') === 'feature');
check('status: processing to completed gives it only once', status_action('processing', 'completed') === 'none');
check('status: pending to on hold gives nothing', status_action('pending', 'on-hold') === 'none');
check('status: refund after payment takes it back', status_action('completed', 'refunded') === 'unfeature');
check('status: cancel before payment takes nothing', status_action('on-hold', 'cancelled') === 'none');
check('status: an unknown status does nothing', status_action('processing', 'mystery') === 'none');

echo $failed ? "\n$failed FAILED\n" : "\nALL PASS\n";
exit($failed ? 1 : 0);
