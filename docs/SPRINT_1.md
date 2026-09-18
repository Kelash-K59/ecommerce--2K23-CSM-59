# Sprint 1: System Architecture & Scope Definition

---

## Section 1: Target Audience & Market Focus

- **Primary Persona:** Ayesha, 22, a university student and early-career professional (retail consumer). She regularly buys phone cases, chargers, earbuds, and laptop accessories online, compares prices before buying, and expects a fast, mobile-friendly checkout.
- **Core Pain Point:** Shoppers on large marketplaces face cluttered listings, inconsistent product information, and unclear stock availability, while small retailers of electronics accessories lack a simple, affordable storefront. This platform provides a focused catalog with accurate stock levels, taxonomy-based filtering, and a short path from browsing to a confirmed order.
- **Domain Scope:** Consumer Electronics Accessories (chargers, cables, cases, audio, storage, and peripherals).

---

## Section 2: Minimum Viable Product (MVP) Feature Scope

The MVP consists of five primary user workflows, which is feasible for a team within one academic semester.

**Table 1: MVP Feature Scope Matrix**

| Category | Feature Name | Description | Priority |
|---|---|---|---|
| Authentication | User Registration & Authentication | Password hashing (bcrypt) and JWT-based authentication mechanism. | High (MVP) |
| Catalog | Product List & Search | Product browsing interface with keyword search and taxonomy-based (category) filtering. | High (MVP) |
| Cart | Cart Management | State persistent cart management (item addition, modification, and deletion). | High (MVP) |
| Checkout | Order Processing | Mock payment gateway integration and order object instantiation (order and order items created, stock decremented). | High (MVP) |
| Admin | Inventory Control | Administrative CRUD operations for product inventory and categories. | Medium |

---

## Section 3: Tech Stack Selection & Justification

- **Frontend Framework:** React (built with Vite)
  - **Justification:** React's component-based model maps directly to repeated UI elements such as product cards, cart rows, and checkout forms, and it has the largest ecosystem of the options considered. Next.js was rejected because server-side rendering is unnecessary for an MVP of this size, and Vue.js has fewer e-commerce UI libraries and learning resources. Vite provides fast builds and hot reloading, which speeds up development within the semester timeline.

- **Backend Infrastructure:** Node.js with Express
  - **Justification:** Using JavaScript on both frontend and backend lets the team share one language and tooling, and Express has mature libraries for JWT (`jsonwebtoken`) and password hashing (`bcrypt`). Its non-blocking I/O handles concurrent catalog and cart requests well at the expected scale. Django offers more built-in features but introduces a second language, and Spring Boot adds setup overhead that is disproportionate for a semester project.

- **Database Management System:** PostgreSQL
  - **Justification:** E-commerce data is highly relational (users, orders, order items, products), and order placement requires ACID transactions so stock and orders never become inconsistent. PostgreSQL enforces foreign keys, `CHECK` constraints, and exact `DECIMAL` types for money, which a non-relational store such as MongoDB does not enforce natively. It is also open source and offers richer SQL features than MySQL.

- **Caching & Asynchronous Processing (Optional):** Redis
  - **Justification:** Redis can store user sessions and cache frequently read catalog queries, reducing database load. Unlike Memcached, it supports persistence and richer data structures, which makes it better suited to session storage. It is optional for the MVP, which is designed to work correctly without it, and will be added only if time permits.

---

## Section 4: Entity-Relationship Diagram (ERD)

The relational schema contains seven entities: Users (Accounts), Categories, Products, Carts, Cart_Items, Orders, and Order_Items. `Cart_Items` and `Order_Items` are associative entities that resolve the many-to-many relationships between Products and Carts/Orders.

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    CATEGORIES ||--o{ PRODUCTS : categorizes
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : added_as
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : ordered_in

    USERS {
        INTEGER id PK
        VARCHAR email UK
        VARCHAR password_hash
        VARCHAR full_name
        VARCHAR role
        TIMESTAMP created_at
    }

    CATEGORIES {
        INTEGER id PK
        VARCHAR name UK
        VARCHAR slug UK
    }

    PRODUCTS {
        INTEGER id PK
        INTEGER category_id FK
        VARCHAR name
        TEXT description
        DECIMAL price
        INTEGER stock_quantity
        VARCHAR image_url
        BOOLEAN is_active
        TIMESTAMP created_at
    }

    CARTS {
        INTEGER id PK
        INTEGER user_id FK, UK
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    CART_ITEMS {
        INTEGER id PK
        INTEGER cart_id FK
        INTEGER product_id FK
        INTEGER quantity
    }

    ORDERS {
        INTEGER id PK
        INTEGER user_id FK
        DECIMAL total_amount
        VARCHAR status
        VARCHAR shipping_address
        TIMESTAMP created_at
    }

    ORDER_ITEMS {
        INTEGER id PK
        INTEGER order_id FK
        INTEGER product_id FK
        INTEGER quantity
        DECIMAL unit_price
    }
```

### Relationships & Cardinality

| Relationship | Cardinality | Constraint |
|---|---|---|
| Users → Carts | 1:1 | Each user has at most one cart (`carts.user_id` is UNIQUE). |
| Users → Orders | 1:N | A user places many orders; each order belongs to exactly one user. |
| Categories → Products | 1:N | A category groups many products; each product belongs to one category. |
| Carts → Cart_Items | 1:N | A cart contains many items; each item belongs to one cart. |
| Orders → Order_Items | 1:N | An order contains one or more items; each item belongs to one order. |
| Products ↔ Carts | N:M | Resolved by the associative entity `Cart_Items`. |
| Products ↔ Orders | N:M | Resolved by the associative entity `Order_Items`. |

### Attribute Definitions

| Table | Column | SQL Data Type | Key / Constraints |
|---|---|---|---|
| **users** | id | INTEGER | PK, auto-increment |
| | email | VARCHAR(255) | NOT NULL, UNIQUE |
| | password_hash | VARCHAR(255) | NOT NULL |
| | full_name | VARCHAR(100) | NOT NULL |
| | role | VARCHAR(20) | NOT NULL, DEFAULT 'customer', CHECK IN ('customer', 'admin') |
| | created_at | TIMESTAMP | NOT NULL, DEFAULT CURRENT_TIMESTAMP |
| **categories** | id | INTEGER | PK, auto-increment |
| | name | VARCHAR(100) | NOT NULL, UNIQUE |
| | slug | VARCHAR(120) | NOT NULL, UNIQUE |
| **products** | id | INTEGER | PK, auto-increment |
| | category_id | INTEGER | FK → categories(id), NOT NULL |
| | name | VARCHAR(200) | NOT NULL |
| | description | TEXT | NULL |
| | price | DECIMAL(10,2) | NOT NULL, CHECK (price >= 0) |
| | stock_quantity | INTEGER | NOT NULL, DEFAULT 0, CHECK (stock_quantity >= 0) |
| | image_url | VARCHAR(500) | NULL |
| | is_active | BOOLEAN | NOT NULL, DEFAULT TRUE |
| | created_at | TIMESTAMP | NOT NULL, DEFAULT CURRENT_TIMESTAMP |
| **carts** | id | INTEGER | PK, auto-increment |
| | user_id | INTEGER | FK → users(id), NOT NULL, UNIQUE |
| | created_at | TIMESTAMP | NOT NULL, DEFAULT CURRENT_TIMESTAMP |
| | updated_at | TIMESTAMP | NOT NULL, DEFAULT CURRENT_TIMESTAMP |
| **cart_items** | id | INTEGER | PK, auto-increment |
| | cart_id | INTEGER | FK → carts(id), NOT NULL, ON DELETE CASCADE |
| | product_id | INTEGER | FK → products(id), NOT NULL |
| | quantity | INTEGER | NOT NULL, CHECK (quantity > 0); UNIQUE (cart_id, product_id) |
| **orders** | id | INTEGER | PK, auto-increment |
| | user_id | INTEGER | FK → users(id), NOT NULL |
| | total_amount | DECIMAL(10,2) | NOT NULL, CHECK (total_amount >= 0) |
| | status | VARCHAR(20) | NOT NULL, DEFAULT 'pending', CHECK IN ('pending', 'paid', 'shipped', 'delivered', 'cancelled') |
| | shipping_address | VARCHAR(500) | NOT NULL |
| | created_at | TIMESTAMP | NOT NULL, DEFAULT CURRENT_TIMESTAMP |
| **order_items** | id | INTEGER | PK, auto-increment |
| | order_id | INTEGER | FK → orders(id), NOT NULL, ON DELETE CASCADE |
| | product_id | INTEGER | FK → products(id), NOT NULL |
| | quantity | INTEGER | NOT NULL, CHECK (quantity > 0) |
| | unit_price | DECIMAL(10,2) | NOT NULL (price snapshot at time of purchase) |

### Normalization Notes

The schema is in Third Normal Form (3NF): every non-key attribute depends only on its table's primary key, and category data is stored once in `categories` rather than repeated on each product. `order_items.unit_price` stores the price at purchase time so historical orders stay accurate if a product's price changes later.
