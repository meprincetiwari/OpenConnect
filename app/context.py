from database.production import ProductionDatabase
from database.deliveries import DeliveryRegistry
from database.customer_sessions import SessionRegistry
from database.conversation_topics import TopicRegistry
from database.active_sessions import ActiveSessionRegistry
from database.customer_consent import ConsentRegistry

from app.session_manager import SessionManager
from app.session_router import SessionRouter
from app.customer_service import CustomerService
from app.dispatcher import MessageDispatcher


class ApplicationContext:

    def __init__(
        self,
        database_path=None,
        manager=None,
        client_factory=None
    ):

        self.database = ProductionDatabase(
            database_path
        )

        self.database.initialize()

        self.deliveries = DeliveryRegistry(
            self.database
        )

        self.deliveries.initialize()

        self.sessions = SessionRegistry(
            self.database
        )

        self.sessions.initialize()
        self.topics = TopicRegistry(self.database)
        self.topics.initialize()

        self.active_sessions = ActiveSessionRegistry(
            self.database
        )

        self.active_sessions.initialize()

        self.consent = ConsentRegistry(
            self.database
        )

        self.consent.initialize()

        self.manager = (
            manager if manager is not None
            else SessionManager()
        )

        self.router = SessionRouter(
            self.sessions,
            self.manager
        )

        options = {}

        if client_factory is not None:
            options["client_factory"] = client_factory

        self.customers = CustomerService(
            self.sessions,
            self.active_sessions,
            self.manager,
            self.router,
            **options
        )

        self.dispatcher = MessageDispatcher(
            self.database,
            self.customers,
            self.consent.has_consent
        )

    def shutdown(self):

        self.manager.shutdown()
