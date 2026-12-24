import unittest
from unittest.mock import Mock
from cloudpilot import Fleet

class Tests(unittest.TestCase):
    def setUp(self):
        session = Mock()
        session.client.return_value.get_caller_identity.return_value = {"Account":"000000000000"}
        self.f = Fleet(session, "ap-south-1")
        self.c = self.f.client
        self.c.describe_instance_types.return_value = {"InstanceTypes": []}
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

    def test_hardware(self):
        self.i["BlockDeviceMappings"] = [{"Ebs":{"VolumeId":"vol-demo"}}]
        self.c.describe_instance_types.return_value = {"InstanceTypes":[dict(
            InstanceType="t3.large", MemoryInfo={"SizeInMiB":8192}, VCpuInfo={"DefaultVCpus":2})]}
        self.c.describe_volumes.return_value = {"Volumes":[dict(
            VolumeId="vol-demo", Size=64, VolumeType="gp3", Encrypted=True)]}
        item = self.f.list()[0]
        self.assertEqual((item["ram"], item["cpu"], item["storage"]), (8, 2, 64))
        self.assertTrue(item["volumes"][0]["encrypted"])
        self.c.describe_volumes.side_effect = PermissionError()
        self.assertNotIn("storage", self.f.list()[0])

    def test_bulk(self):
        self.f.control = True
        self.c.get_paginator.return_value.paginate.return_value[1]["Reservations"][0]["Instances"].append(
            dict(self.i, InstanceId="i-two"))
        for invalid in [[], ["i-test", "bad"], ["i-test"] * 2, list(range(21))]:
            with self.assertRaises(ValueError):
                self.f.change("start", invalid)
        self.c.start_instances.assert_not_called()
        ids = ["i-test", "i-two"]
        self.f.change("start", ids)
        self.c.start_instances.assert_called_once_with(InstanceIds=ids)
        self.i["State"] = {"Name":"running"}
        with self.assertRaises(ValueError):
            self.f.change("reboot", ids)
        self.c.reboot_instances.assert_not_called()
        self.f.change("reboot", ids[:1])
        self.c.reboot_instances.assert_called_once_with(InstanceIds=ids[:1])

    def test_control_gate(self):
        for action in ("rename", "snapshot", "reboot", "stop", "start"):
            with self.assertRaises(ValueError):
                self.f.change(action, ["i-test"], "new")
        self.c.create_snapshots.assert_not_called()
        self.c.create_tags.assert_not_called()

    def test_name_and_backup(self):
        self.f.control = True
        for value in (" ", "x"*81, None):
            with self.assertRaises(ValueError):
                self.f.change("rename", "i-test", value)
        self.f.change("rename", ["i-test"], "Work")
        self.c.create_tags.assert_called_once_with(Resources=["i-test"], Tags=[dict(Key="Name", Value="Work")])
        with self.assertRaises(ValueError):
            self.f.change("snapshot", ["i-test"])
        self.i["BlockDeviceMappings"] = [{"Ebs":{"VolumeId":"vol-demo"}}]
        self.c.create_snapshots.return_value = {"Snapshots":[{"SnapshotId":"snap-demo"}]}
        self.assertEqual(self.f.change("snapshot", ["i-test"]), {"snapshots":["snap-demo"]})
        self.assertFalse(self.c.create_snapshots.call_args.kwargs["InstanceSpecification"]["ExcludeBootVolume"])
