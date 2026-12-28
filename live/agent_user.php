<?php
// Creates the shop user that the agent signs in with, and prints its key once. It may read and edit orders, record refunds and read products. It cannot delete anything or list customers.
$can = array( 'read', 'read_private_products', 'read_private_shop_orders', 'publish_shop_orders', 'edit_shop_orders', 'edit_others_shop_orders', 'edit_published_shop_orders', 'edit_private_shop_orders' );
remove_role( 'support_agent' );
add_role( 'support_agent', 'Support agent', array_fill_keys( $can, true ) );
$user = get_user_by( 'login', 'support-agent' );
$id   = $user ? $user->ID : wp_insert_user( array( 'user_login' => 'support-agent', 'user_pass' => wp_generate_password( 40 ), 'user_email' => 'support-agent@example.com', 'role' => 'support_agent' ) );
WP_Application_Passwords::delete_all_application_passwords( $id );
list( $key ) = WP_Application_Passwords::create_new_application_password( $id, array( 'name' => 'live agent' ) );
echo "SHOP_KEY=$key\n";
