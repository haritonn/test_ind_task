"""Request-level protection in addition to the E2E fixture's explicit consent gate."""
import logging
from urllib.parse import parse_qs, urlsplit

log = logging.getLogger('automation.safety')

# Observed cart actions only. A prefix/substring match must NOT permit arbitrary endpoints.
CART_ENDPOINTS = {
    '/local/ajax/a_new_cart2.php', '/local/ajax/ajax-products-cart.php',
    '/local/ajax/formatCart.php', '/local/ajax/order4.php', '/cart/add/',
    '/local/ajax/get-cart-product-popup.php',
}
CONTACT_ENDPOINTS = {'/local/ajax/oneclickorder2.php', '/local/ajax/order3.php'}


class RequestGuard:
    def __init__(self, base_url: str, permit_orders: bool = False):
        self.host = urlsplit(base_url).netloc
        self.permit_orders = permit_orders
        self.blocked: set[str] = set()

    def allowed(self, url: str, method: str, post_data: str = '', navigation=False) -> bool:
        parsed = urlsplit(url)
        same = parsed.netloc == self.host
        if navigation and not same and parsed.scheme in {'http', 'https'}:
            return False  # Never follow a payment link to a bank.
        if method in {'GET', 'HEAD', 'OPTIONS'}:
            # /order/?ORDER_ID is a saved order view; other GET query actions may mutate the order.
            if same and parsed.path in CONTACT_ENDPOINTS:
                return self.permit_orders
            return True
        if not same:
            # Never log third-party payloads or send private data to analytics through the tests.
            return False
        if parsed.path == '/personal/profile/':
            data = parse_qs(post_data)
            return data.get('AUTH_FORM') == ['Y'] and data.get('TYPE') == ['AUTH']
        if parsed.path in CART_ENDPOINTS:
            return True
        if parsed.path in CONTACT_ENDPOINTS:
            return self.permit_orders
        return False

    def route(self, route):
        req = route.request
        top_level_navigation = (req.is_navigation_request() and req.frame.parent_frame is None)
        if self.allowed(req.url, req.method, req.post_data or '', top_level_navigation):
            route.continue_()
        else:
            # Exclude query strings and payloads: order refresh URLs contain contacts and sessid.
            path = urlsplit(req.url).path
            self.blocked.add(path)
            log.debug('Blocked request: %s %s (payload withheld)', req.method, path)
            route.abort('blockedbyclient')
