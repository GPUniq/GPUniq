import unittest
from unittest.mock import Mock, call
from uuid import UUID

from gpuniq.instances import Instances
from gpuniq.marketplace import Marketplace


class OrderContractTests(unittest.TestCase):
    def setUp(self):
        self.http = Mock()
        self.market = Marketplace(self.http)
        self.instances = Instances(self.http)
        self.job = "cc79611a-35b6-485b-a302-de244d7455d2"

    def test_legacy_requests_do_not_gain_fields(self):
        body = {"agent_id": 25, "gpu_required": 0, "pricing_type": "month"}
        self.market.create_order(25)
        self.market.create_order_async(25)
        self.assertEqual(self.http.post.call_args_list, [
            call("/marketplace/order", json=body),
            call("/marketplace/order/async", json=body),
        ])
        self.instances.list()
        self.http.get.assert_called_once_with("/instances/my", params={"page": 1, "page_size": 20})

    def test_retry_uses_the_same_key_and_options_on_both_methods(self):
        options = dict(idempotency_key="controller-12", startup_timeout_seconds=320,
                       lease_seconds=300, disk_gb=30, web_ports={"app": 5000},
                       volume_id=7, docker_image="ubuntu", ssh_key_ids=[3])
        self.http.post.return_value = {"job_id": self.job}
        for submit in (self.market.create_order, self.market.create_order_async):
            receipt = submit(25, pricing_type="minute", **options)
            self.assertEqual(receipt["job_id"], self.job)
            self.http.post.assert_called_with(
                "/marketplace/order/async",
                json=dict(agent_id=25, gpu_required=0, pricing_type="minute", **options),
            )
        self.assertEqual(self.http.post.call_count, 2)

    def test_cancel_uuid_or_numeric_id_and_renew(self):
        self.instances.delete(self.job)
        self.instances.delete(UUID(self.job))
        self.instances.delete(405)
        self.assertEqual(self.http.delete.call_args_list, [
            call("/instances/" + self.job), call("/instances/" + self.job), call("/instances/405"),
        ])
        self.instances.renew_lease(405, 300)
        self.http.put.assert_called_once_with("/instances/405/lease", json={"lease_seconds": 300})
        self.instances.list(active_only=True, page=2)
        self.http.get.assert_called_once_with(
            "/instances/my", params={"page": 2, "page_size": 20, "active_only": True}
        )

    def test_invalid_path_never_reaches_transport(self):
        with self.assertRaises(ValueError):
            self.instances.delete("../other")
        self.http.delete.assert_not_called()
