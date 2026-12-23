<?php
/**
 * Builds the paid step of the funnel on the local WordPress: one WooCommerce product, offline payment only, and a CartFlows funnel
 * with a checkout step and a thank-you step, using CartFlows' own step creation. Safe to run twice.
 *   docker compose run --rm -T cli wp --path=/var/www/html eval-file /tmp/cartflows_setup.php
 */

$title = 'Design visit booking';

$product_id = wc_get_product_id_by_sku( 'design-visit' );
if ( ! $product_id ) {
	$product = new WC_Product_Simple();
	$product->set_name( 'Design visit' );
	$product->set_sku( 'design-visit' );
	$product->set_regular_price( '45' );
	$product->set_virtual( true );
	$product_id = $product->save();
}

update_option( 'woocommerce_currency', 'EUR' );
update_option( 'woocommerce_coming_soon', 'no' );
// Cash on delivery only: no payment provider is connected and no money can move.
update_option( 'woocommerce_cod_settings', array( 'enabled' => 'yes', 'title' => 'Pay at the visit', 'enable_for_virtual' => 'yes' ) );

$existing = get_posts( array( 'post_type' => 'cartflows_flow', 'title' => $title, 'post_status' => 'publish', 'numberposts' => 1 ) );
if ( $existing ) {
	$flow_id = $existing[0]->ID;
} else {
	$flow_id  = wp_insert_post( array( 'post_type' => 'cartflows_flow', 'post_title' => $title, 'post_status' => 'publish' ) );
	$importer = CartFlows_Importer::get_instance();
	$checkout = $importer->create_step( $flow_id, 'checkout', 'Book your design visit' );
	$thanks   = $importer->create_step( $flow_id, 'thankyou', 'Your visit is booked' );
	wp_update_post( array( 'ID' => $checkout, 'post_content' => '[cartflows_checkout]' ) );
	wp_update_post( array( 'ID' => $thanks, 'post_content' => '[cartflows_order_details]' ) );
	update_post_meta( $checkout, 'wcf-checkout-products', array( array( 'product' => $product_id, 'quantity' => 1 ) ) );
}

$steps = get_post_meta( $flow_id, 'wcf-steps', true );
echo wp_json_encode(
	array(
		'product' => $product_id,
		'flow'    => $flow_id,
		'steps'   => array_map( function ( $s ) { return array( 'type' => $s['type'], 'url' => get_permalink( $s['id'] ) ); }, $steps ),
	)
) . "\n";
