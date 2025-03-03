// Initialize cart and UI elements
const cart = new Cart();
const cartModal = document.getElementById('cartModal');
const checkoutModal = document.getElementById('checkoutModal');
const productsGrid = document.getElementById('productsGrid');
const cartItems = document.getElementById('cartItems');
const cartTotal = document.getElementById('cartTotal');
const checkoutBtn = document.getElementById('checkoutBtn');
const payBtn = document.getElementById('payBtn');

// Load cart from localStorage
document.addEventListener('DOMContentLoaded', () => {
    cart.loadCart();
    renderProducts();
    setupEventListeners();
});

// Render all products
function renderProducts() {
    productsGrid.innerHTML = products.map(product => `
        <div class="product-card">
            <img src="${product.image}" alt="${product.name}" class="product-image">
            <div class="product-info">
                <h3 class="product-name">${product.name}</h3>
                <p>${product.description}</p>
                <div class="product-price">$${product.price.toFixed(2)}</div>
                <div class="product-actions">
                    <button onclick="addToCart(${product.id})" class="add-to-cart">Add to Cart</button>
                    <button onclick="buyNow(${product.id})" class="add-to-cart" style="background-color: #48bb78; margin-top: 0.5rem;">Buy Now</button>
                </div>
            </div>
        </div>
    `).join('');
}

// Setup event listeners
function setupEventListeners() {
    // Cart icon click
    document.getElementById('cartIcon').addEventListener('click', () => {
        renderCart();
        cartModal.style.display = 'block';
    });

    // Close modals
    document.querySelectorAll('.close').forEach(closeBtn => {
        closeBtn.addEventListener('click', () => {
            cartModal.style.display = 'none';
            checkoutModal.style.display = 'none';
        });
    });

    // Checkout button
    checkoutBtn.addEventListener('click', () => {
        cartModal.style.display = 'none';
        checkoutModal.style.display = 'block';
    });

    // Payment button
    payBtn.addEventListener('click', processPayment);

    // Close modals when clicking outside
    window.addEventListener('click', (e) => {
        if (e.target === cartModal) cartModal.style.display = 'none';
        if (e.target === checkoutModal) checkoutModal.style.display = 'none';
    });
}

// Add to cart function
function addToCart(productId) {
    const product = products.find(p => p.id === productId);
    if (product) {
        cart.addItem(product);
        showNotification('Added to cart!');
    }
}

// Buy now function
function buyNow(productId) {
    const product = products.find(p => p.id === productId);
    if (product) {
        cart.items = [{ ...product, quantity: 1 }];
        cart.saveCart();
        cart.updateCartCount();
        checkoutModal.style.display = 'block';
    }
}

// Render cart items
function renderCart() {
    cartItems.innerHTML = cart.items.map(item => `
        <div class="cart-item">
            <img src="${item.image}" alt="${item.name}">
            <div class="item-details">
                <div class="item-name">${item.name}</div>
                <div class="item-price">$${item.price.toFixed(2)}</div>
                <div class="item-quantity">
                    <button class="quantity-btn" onclick="updateQuantity(${item.id}, ${item.quantity - 1})">-</button>
                    <span>${item.quantity}</span>
                    <button class="quantity-btn" onclick="updateQuantity(${item.id}, ${item.quantity + 1})">+</button>
                </div>
            </div>
            <button class="remove-item" onclick="removeFromCart(${item.id})">×</button>
        </div>
    `).join('') || '<p>Your cart is empty</p>';
    
    cartTotal.textContent = cart.getTotal().toFixed(2);
}

// Update quantity
function updateQuantity(productId, quantity) {
    cart.updateQuantity(productId, quantity);
    renderCart();
}

// Remove from cart
function removeFromCart(productId) {
    cart.removeItem(productId);
    renderCart();
}

// Process payment
function processPayment() {
    const selectedPayment = document.querySelector('input[name="payment"]:checked');
    if (!selectedPayment) {
        alert('Please select a payment method');
        return;
    }

    // Simulate payment processing
    payBtn.textContent = 'Processing...';
    payBtn.disabled = true;

    setTimeout(() => {
        cart.items = [];
        cart.saveCart();
        cart.updateCartCount();
        checkoutModal.style.display = 'none';
        showNotification('Payment successful! Thank you for your purchase.');
        payBtn.textContent = 'Complete Payment';
        payBtn.disabled = false;
    }, 2000);
}

// Show notification
function showNotification(message) {
    const notification = document.createElement('div');
    notification.className = 'notification';
    notification.textContent = message;
    document.body.appendChild(notification);

    setTimeout(() => {
        notification.remove();
    }, 3000);
}

// Add notification styles
const style = document.createElement('style');
style.textContent = `
    .notification {
        position: fixed;
        bottom: 20px;
        right: 20px;
        background-color: #48bb78;
        color: white;
        padding: 1rem 2rem;
        border-radius: 4px;
        animation: slideIn 0.3s ease-out;
        z-index: 1000;
    }

    @keyframes slideIn {
        from {
            transform: translateX(100%);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }
`;
document.head.appendChild(style);