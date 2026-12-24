import unittest
from unittest.mock import Mock
from cloudpilot import Fleet

class Tests(unittest.TestCase):
    def setUp(self):
        session = Mock()
        session.client.return_value.get_caller_identity.return_value = {"Account":"000000000000"}
        self.f = Fleet(session, "ap-south-1")
        self.c = self.f.client
        self.i = dict(InstanceId="i-test",InstanceType="t3.large",RootDeviceType="ebs",State=dict(Name="stopped"))
        self.c.get_paginator.return_value.paginate.return_value = [
            dict(Reservations=[]),dict(Reservations=[dict(Instances=[self.i])])]

    def test_readonly(self):
        with self.assertRaises(ValueError):
            self.f.change("start","i-test")
        self.c.start_instances.assert_not_called()

    def test_state(self):
        self.f.control = True
        self.f.change("start","i-test")
        self.c.start_instances.assert_called_once_with(InstanceIds=["i-test"])
        self.i["State"]["Name"]="running"
        self.f.change("stop","i-test")
        self.c.stop_instances.assert_called_once_with(InstanceIds=["i-test"])

    def test_reject(self):
        self.f.control=True
        for action,target in [("stop","i-test"),("terminate","i-test"),("start","i-other")]:
            with self.assertRaises(ValueError):
                self.f.change(action,target)

    def test_inventory(self):
        self.assertEqual(self.f.list()[0]["ip"],"")
        self.i["State"]["Name"]="terminated"
        self.assertEqual(self.f.list(),[])
