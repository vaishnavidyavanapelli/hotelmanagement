# StayEase – Hotel Management System

A full-stack hotel room booking and management website built with Python Flask, SQLite, HTML, CSS and JavaScript.

## Features
- Manager login and dashboard with total, available and occupied room counts
- Configure Single AC, Single Non-AC, Double AC and Double Non-AC rooms and nightly prices
- Customer booking with name, phone, city, member count, duration and partial/full payment
- Automatic bill and outstanding due calculation
- Room inventory updates immediately after a confirmed booking
- Manager booking list, additional payment collection and checkout
- Checkout is blocked while a booking has outstanding dues; successful checkout releases the room
- SQLite persistence across application restarts

## Run on Windows
1. Extract `hotel_management_system.zip`.
2. Open Command Prompt in the extracted `hotel_management_system` folder.
3. Create and activate a virtual environment (recommended):
   ```bat
   py -m venv venv
   venv\Scripts\activate
   ```
4. Install dependencies:
   ```bat
   pip install -r requirements.txt
   ```
5. Start the website:
   ```bat
   python app.py
   ```
6. Open http://127.0.0.1:5000 in your browser.

## First-time setup
- Manager login: **admin**
- Password: **admin123**
- Sign in, open **Configure**, enter the number of rooms and price per night for each category, then save.
- Customers can then use **New Booking**. Manager can view bookings, add payments and checkout customers.

## Important notes
- Currency is displayed in Indian rupees (₹).
- Inventory cannot be reconfigured after booking records exist; this protects booking history. Start with a fresh `hotel.db` file if you are testing and want to reset all local data (stop the app first).
- The demo manager credentials are for local development only. Change the login implementation and `SECRET_KEY` before deploying publicly. Use a production WSGI server and HTTPS for deployment; do not use Flask's debug server in production.
