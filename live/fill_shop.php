<?php
// Runs inside the shop. Creates the products and orders that fill_shop.py sends, through WooCommerce's own functions.
if ( wc_get_orders( array( 'limit' => 1 ) ) || wc_get_products( array( 'limit' => 1 ) ) ) {
	WP_CLI::error( 'The shop already has products or orders. Nothing was changed.' );
}
$data = json_decode( file_get_contents( 'php://stdin' ), true );
add_filter( 'pre_wp_mail', '__return_true' ); // the customers are made up, so nobody gets an email

update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'timezone_string', 'UTC' );
update_option( 'show_on_front', 'page' );
update_option( 'page_on_front', wc_get_page_id( 'shop' ) );

$by_name = array();
foreach ( $data['products'] as $item ) {
	$by_name[ $item['name'] ][] = $item;
}
$made = array(); // the benchmark's item: the shop's variation
foreach ( $by_name as $name => $items ) {
	$attributes = array();
	foreach ( array_keys( $items[0]['options'] ) as $position => $option ) {
		$attribute = new WC_Product_Attribute();
		$attribute->set_name( $option );
		$attribute->set_options( array_values( array_unique( array_map( fn( $i ) => (string) $i['options'][ $option ], $items ) ) ) );
		$attribute->set_position( $position );
		$attribute->set_visible( true );
		$attribute->set_variation( true );
		$attributes[] = $attribute;
	}
	$product = new WC_Product_Variable();
	$product->set_name( $name );
	$product->set_status( 'publish' );
	$product->set_attributes( $attributes );
	$product->save();
	foreach ( $items as $item ) {
		$variation = new WC_Product_Variation();
		$variation->set_parent_id( $product->get_id() );
		$variation->set_attributes( array_combine( array_map( 'sanitize_title', array_keys( $item['options'] ) ), array_map( 'strval', $item['options'] ) ) );
		$variation->set_regular_price( wc_format_decimal( $item['cents'] / 100, 2 ) );
		$variation->set_stock_status( $item['available'] ? 'instock' : 'outofstock' );
		$variation->set_sku( $item['item_id'] );
		$variation->save();
		$made[ $item['item_id'] ] = $variation;
	}
	WC_Product_Variable::sync( $product->get_id() );
}

// WooCommerce has no "delivered". A completed order counts as delivered on the day it was completed.
$statuses = array( 'processing' => 'processing', 'delivered' => 'completed', 'cancelled' => 'cancelled' );
foreach ( $data['orders'] as $row ) {
	$names   = explode( ' ', $row['customer'], 2 );
	$address = array_merge( $row['address'], array( 'first_name' => $names[0], 'last_name' => $names[1] ?? '' ) );
	$order   = new WC_Order();
	$order->set_currency( 'USD' );
	$order->set_address( array_merge( $address, array( 'email' => $row['email'] ) ), 'billing' );
	$order->set_address( $address, 'shipping' );
	$order->set_payment_method_title( 'Demo payment' );
	foreach ( $row['items'] as list( $item_id, $cents ) ) {
		$paid = $cents / 100;
		$order->add_product( $made[ $item_id ], 1, array( 'subtotal' => $paid, 'total' => $paid ) );
	}
	if ( $row['final_sale'] ) { // the shop's rule: what is bought with this code cannot be returned
		$coupon = new WC_Order_Item_Coupon();
		$coupon->set_code( 'final-sale' );
		$order->add_item( $coupon );
	}
	$order->calculate_totals( false );
	$done = $row['delivered_on'] ? strtotime( $row['delivered_on'] . ' 12:00 UTC' ) : null;
	$order->set_date_created( ( $done ?? time() ) - 5 * DAY_IN_SECONDS );
	$order->set_date_paid( ( $done ?? time() ) - 5 * DAY_IN_SECONDS );
	$order->set_status( $statuses[ $row['status'] ] );
	if ( $done ) {
		$order->set_date_completed( $done );
	}
	$order->save();
	if ( $row['refunded'] ) {
		wc_create_refund( array( 'order_id' => $order->get_id(), 'amount' => $order->get_total(), 'reason' => 'Refunded before', 'refund_payment' => false ) );
	}
	if ( str_starts_with( $row['test_id'], '#W900000' ) ) {
		WP_CLI::log( "{$row['test_id']} is order #{$order->get_id()}, {$order->get_status()}, \${$order->get_total()}, {$row['delivered_on']}" . ( $row['final_sale'] ? ', final sale' : '' ) );
	}
}
WP_CLI::success( count( $by_name ) . ' products, ' . count( $made ) . ' variants and ' . count( $data['orders'] ) . ' orders created.' );
