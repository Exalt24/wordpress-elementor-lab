<?php
/**
 * Directory lab rules with no WordPress calls, so they run in plain PHP and tests/test_logic.php can feed them good and hostile input.
 *
 * Three jobs: put pinned listings first in a result, decide who may buy a featured slot for which listing, and work out when a bought slot ends.
 */
namespace DirectoryLab;

const FEATURE_STATUSES   = ['processing', 'completed'];
const UNFEATURE_STATUSES = ['cancelled', 'refunded', 'failed'];
const MAX_DAYS           = 365;

/** Cleans a list of ids: whole numbers above zero, no repeats, first seen order kept. */
function clean_ids($ids): array
{
    $out = [];
    foreach ((array) $ids as $id) {
        if (is_int($id) || (is_string($id) && ctype_digit($id))) {
            $n = (int) $id;
            if ($n > 0 && !in_array($n, $out, true)) {
                $out[] = $n;
            }
        }
    }
    return $out;
}

/**
 * Puts the pinned listings first and leaves the rest of the order as it was, so a featured listing still sorts above a normal one
 * and a pinned one sorts above both. Only whole numbers reach the SQL text.
 */
function pin_orderby(string $orderby, $pinned, string $table = 'wp_posts'): string
{
    $ids = clean_ids($pinned);
    if (!$ids || !preg_match('/^[A-Za-z0-9_]+$/', $table)) {
        return $orderby;
    }
    $lead = "CASE WHEN {$table}.ID IN (" . implode(',', $ids) . ') THEN 0 ELSE 1 END ASC';
    return trim($orderby) === '' ? $lead : $lead . ', ' . $orderby;
}

/** Days a bought slot lasts, kept between 1 and a year; anything unreadable falls back to 30. */
function clamp_days($days): int
{
    if (!is_numeric($days)) {
        return 30;
    }
    return max(1, min(MAX_DAYS, (int) $days));
}

/** The time a slot bought at $start ends; 0 when the start is not a real time. */
function feature_until(int $start, $days): int
{
    return $start > 0 ? $start + clamp_days($days) * 86400 : 0;
}

/** A slot is live only while its end time is still ahead; a missing end time is not live. */
function feature_active(int $until, int $now): bool
{
    return $until > 0 && $until > $now;
}

/** Only the author of a published listing may buy a featured slot for it. */
function can_feature(array $listing, int $user_id): bool
{
    return $user_id > 0
        && ($listing['type'] ?? '') === 'at_biz_dir'
        && ($listing['status'] ?? '') === 'publish'
        && (int) ($listing['author'] ?? 0) === $user_id;
}

/** The listings an order pays to feature: its lines for the featured product that carry a listing id. */
function order_listing_ids(array $lines, int $product_id): array
{
    $ids = [];
    foreach ($lines as $line) {
        if ((int) ($line['product_id'] ?? 0) === $product_id && $product_id > 0) {
            $ids[] = $line['listing_id'] ?? 0;
        }
    }
    return clean_ids($ids);
}

/** What an order status change does to the slot: 'feature', 'unfeature' or 'none'. A slot is only taken back when it had been given. */
function status_action(string $from, string $to): string
{
    $was_paid = in_array($from, FEATURE_STATUSES, true);
    $is_paid  = in_array($to, FEATURE_STATUSES, true);
    if ($is_paid && !$was_paid) {
        return 'feature';
    }
    if ($was_paid && in_array($to, UNFEATURE_STATUSES, true)) {
        return 'unfeature';
    }
    return 'none';
}
