import psycopg2
from psycopg2 import sql, pool
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
import os
from typing import List, Dict, Optional, Any
from datetime import datetime
import json


class Database:
    def __init__(self):
        self.connection_pool = None

    def connect(self, host='localhost', port=5432, database='bikesharing',
                user='postgres', password='postgres'):
        """Инициализация пула соединений с БД"""
        try:
            self.connection_pool = pool.SimpleConnectionPool(
                1, 20,  # min, max connections
                host=host,
                port=port,
                database=database,
                user=user,
                password=password
            )
            self.create_tables()
            print("База данных успешно подключена")
        except Exception as e:
            print(f"Ошибка подключения к БД: {e}")
            raise

    @contextmanager
    def get_connection(self):
        """Контекстный менеджер для получения соединения из пула"""
        conn = self.connection_pool.getconn()
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            self.connection_pool.putconn(conn)

    def create_tables(self):
        """Создание всех необходимых таблиц"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                # Таблица магазинов
                cur.execute("""
                            CREATE TABLE IF NOT EXISTS shops
                            (
                                id
                                SERIAL
                                PRIMARY
                                KEY,
                                name
                                VARCHAR
                            (
                                255
                            ) NOT NULL,
                                address TEXT NOT NULL,
                                phone VARCHAR
                            (
                                50
                            ) NOT NULL,
                                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                                )
                            """)

                # Таблица транспорта
                cur.execute("""
                            CREATE TABLE IF NOT EXISTS rental_transport
                            (
                                id
                                VARCHAR
                            (
                                50
                            ) PRIMARY KEY,
                                shop_id INTEGER NOT NULL REFERENCES shops
                            (
                                id
                            ) ON DELETE CASCADE,
                                name VARCHAR
                            (
                                255
                            ) NOT NULL,
                                brand VARCHAR
                            (
                                255
                            ) NOT NULL,
                                type VARCHAR
                            (
                                50
                            ) NOT NULL,
                                price_per_hour DECIMAL
                            (
                                10,
                                2
                            ) NOT NULL,
                                is_available BOOLEAN DEFAULT TRUE,
                                description TEXT,
                                image_url VARCHAR
                            (
                                500
                            ),
                                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                                )
                            """)

                # Таблица заказов
                cur.execute("""
                            CREATE TABLE IF NOT EXISTS rental_orders
                            (
                                order_id
                                VARCHAR
                            (
                                50
                            ) PRIMARY KEY,
                                transport_id VARCHAR
                            (
                                50
                            ) NOT NULL REFERENCES rental_transport
                            (
                                id
                            ),
                                shop_id INTEGER NOT NULL REFERENCES shops
                            (
                                id
                            ),
                                hours INTEGER NOT NULL,
                                total_price DECIMAL
                            (
                                10,
                                2
                            ) NOT NULL,
                                start_time TIMESTAMP NOT NULL,
                                end_time TIMESTAMP NOT NULL,
                                customer_name VARCHAR
                            (
                                255
                            ) NOT NULL,
                                customer_phone VARCHAR
                            (
                                50
                            ) NOT NULL,
                                status VARCHAR
                            (
                                50
                            ) DEFAULT 'active',
                                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                                )
                            """)

                # Создание индексов для оптимизации
                cur.execute("""
                            CREATE INDEX IF NOT EXISTS idx_transport_shop
                                ON rental_transport(shop_id)
                            """)
                cur.execute("""
                            CREATE INDEX IF NOT EXISTS idx_orders_shop
                                ON rental_orders(shop_id)
                            """)
                cur.execute("""
                            CREATE INDEX IF NOT EXISTS idx_orders_transport
                                ON rental_orders(transport_id)
                            """)
                cur.execute("""
                            CREATE INDEX IF NOT EXISTS idx_orders_status
                                ON rental_orders(status)
                            """)

                print("Таблицы успешно созданы/проверены")

    # Методы для работы с магазинами
    def get_all_shops(self) -> List[Dict[str, Any]]:
        """Получение всех магазинов"""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT id, name, address, phone FROM shops ORDER BY id")
                return cur.fetchall()

    def get_shop(self, shop_id: int) -> Optional[Dict[str, Any]]:
        """Получение магазина по ID"""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT id, name, address, phone FROM shops WHERE id = %s", (shop_id,))
                return cur.fetchone()

    def add_shop(self, name: str, address: str, phone: str) -> int:
        """Добавление нового магазина"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                            INSERT INTO shops (name, address, phone)
                            VALUES (%s, %s, %s) RETURNING id
                            """, (name, address, phone))
                return cur.fetchone()[0]

    def init_shops(self, shops_data: List[Dict]):
        """Инициализация тестовых данных магазинов"""
        for shop in shops_data:
            existing = self.get_shop(shop['id'])
            if not existing:
                with self.get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("""
                                    INSERT INTO shops (id, name, address, phone)
                                    VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING
                                    """, (shop['id'], shop['name'], shop['address'], shop['phone']))

    # Методы для работы с транспортом
    def get_transports_by_shop(self, shop_id: int) -> List[Dict[str, Any]]:
        """Получение транспорта магазина"""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                            SELECT id,
                                   shop_id,
                                   name,
                                   brand,
                                   type,
                                   price_per_hour,
                                   is_available,
                                   description,
                                   image_url
                            FROM rental_transport
                            WHERE shop_id = %s
                            ORDER BY name
                            """, (shop_id,))
                return cur.fetchall()

    def get_transport(self, transport_id: str) -> Optional[Dict[str, Any]]:
        """Получение транспорта по ID"""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                            SELECT id,
                                   shop_id,
                                   name,
                                   brand,
                                   type,
                                   price_per_hour,
                                   is_available,
                                   description,
                                   image_url
                            FROM rental_transport
                            WHERE id = %s
                            """, (transport_id,))
                return cur.fetchone()

    def add_transport(self, transport: Dict) -> None:
        """Добавление транспорта"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                            INSERT INTO rental_transport
                            (id, shop_id, name, brand, type, price_per_hour, is_available, description, image_url)
                            VALUES (%(id)s, %(shop_id)s, %(name)s, %(brand)s, %(type)s,
                                    %(price_per_hour)s, %(is_available)s, %(description)s,
                                    %(image_url)s) ON CONFLICT (id) DO
                            UPDATE SET
                                name = EXCLUDED.name,
                                brand = EXCLUDED.brand,
                                type = EXCLUDED.type,
                                price_per_hour = EXCLUDED.price_per_hour,
                                is_available = EXCLUDED.is_available,
                                description = EXCLUDED.description,
                                image_url = EXCLUDED.image_url,
                                updated_at = CURRENT_TIMESTAMP
                            """, transport)

    def update_transport_availability(self, transport_id: str, is_available: bool) -> None:
        """Обновление доступности транспорта"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                            UPDATE rental_transport
                            SET is_available = %s,
                                updated_at   = CURRENT_TIMESTAMP
                            WHERE id = %s
                            """, (is_available, transport_id))

    # Методы для работы с заказами
    def create_order(self, order: Dict) -> str:
        """Создание нового заказа"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                            INSERT INTO rental_orders
                            (order_id, transport_id, shop_id, hours, total_price,
                             start_time, end_time, customer_name, customer_phone, status)
                            VALUES (%(order_id)s, %(transport_id)s, %(shop_id)s, %(hours)s,
                                    %(total_price)s, %(start_time)s, %(end_time)s,
                                    %(customer_name)s, %(customer_phone)s, 'active')
                            """, order)
                return order['order_id']

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Получение заказа по ID"""
        with self.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM rental_orders WHERE order_id = %s", (order_id,))
                return cur.fetchone()

    def close_orders(self) -> None:
        """Закрытие просроченных заказов и освобождение транспорта"""
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                # Закрываем просроченные заказы
                cur.execute("""
                            UPDATE rental_orders
                            SET status = 'completed'
                            WHERE status = 'active'
                              AND end_time < NOW()
                            """)

                # Освобождаем транспорт для завершенных заказов
                cur.execute("""
                            UPDATE rental_transport rt
                            SET is_available = TRUE FROM rental_orders ro
                            WHERE rt.id = ro.transport_id
                              AND ro.status = 'completed'
                              AND ro.end_time
                                < NOW()
                              AND rt.is_available = FALSE
                            """)


# Создаем глобальный экземпляр БД
db = Database()