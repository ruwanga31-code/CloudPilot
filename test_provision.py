import unittest
from unittest.mock import Mock, patch
from provision import review, apply_plan


class Allowed(Exception):
    response = {"Error": {"Code": "DryRunOperation"}}


def dry(**kwargs):
    if kwargs.get("DryRun"):
        raise Allowed()
    return {"Instances": [{"InstanceId": "i-new"}]}


class Provision(unittest.TestCase):
    def setUp(self):
        self.f = Mock(control=True, pending=None)
        self.c = self.f.client
        self.i = dict(InstanceId="i-source", State=dict(Name="running"), RootDeviceType="ebs",
                      ImageId="ami-demo", InstanceType="m7i-flex.large", KeyName="test",
                      SubnetId="subnet-demo", SecurityGroups=[dict(GroupId="sg-demo")],
                      BlockDeviceMappings=[{"Ebs":{"VolumeId":"vol-demo"}}])
        self.c.describe_instances.return_value = {"Reservations":[{"Instances":[self.i]}]}
        self.v = dict(Size=32, VolumeType="gp3", Attachments=[
            dict(InstanceId="i-source", State="attached")])
        self.c.describe_volumes.return_value = {"Volumes":[self.v]}
        self.c.describe_images.return_value = dict(Images=[dict(
            RootDeviceName="/dev/sda1", State="available",
            BlockDeviceMappings=[dict(DeviceName="/dev/sda1", Ebs=dict(VolumeSize=30))])])
        self.c.run_instances.side_effect = self.c.modify_volume.side_effect = dry
        self.new = dict(op="create", name="New", source="i-source", size=64)
        self.grow = dict(op="grow", source="i-source", size=64, old=32, volume="vol-demo")

    def test_dry_run_and_single_launch(self):
        ticket = review(self.f, self.new)["ticket"]
        self.assertTrue(self.c.run_instances.call_args.kwargs["DryRun"])
        self.assertIn("i-new", apply_plan(self.f, ticket)["message"])
        kw = self.c.run_instances.call_args.kwargs
        self.assertEqual(kw["MaxCount"], 1)
        self.assertFalse(kw["NetworkInterfaces"][0]["AssociatePublicIpAddress"])
        self.assertEqual(kw["ClientToken"], ticket)
        with self.assertRaises(ValueError):
            apply_plan(self.f, ticket)

    def test_increase_same_disk(self):
        d=dict(self.grow,increase=10,size=42)
        for invalid in [0,-1,10.5,9,True]:
            with self.assertRaises(ValueError):
                review(self.f,dict(d,increase=invalid))
        preview=review(self.f,d)
        self.assertIn("32 to 42",preview["summary"])
        apply_plan(self.f,preview["ticket"])
        self.c.modify_volume.assert_called_with(VolumeId="vol-demo",Size=42)
        self.c.create_volume.assert_not_called()

    def test_grow(self):
        ticket = review(self.f, self.grow)["ticket"]
        self.c.modify_volume.assert_called_once_with(VolumeId="vol-demo", Size=64, DryRun=True)
        apply_plan(self.f, ticket)
        self.c.modify_volume.assert_called_with(VolumeId="vol-demo", Size=64)

    def test_reject_invalid_requests(self):
        for d in [dict(self.grow,size=32),dict(self.grow,size=20),dict(self.grow,size=1.5),
                  dict(self.grow,volume="vol-other"),dict(self.new,size=10),dict(self.new,name=" ")]:
            with self.assertRaises(ValueError):
                review(self.f,d)
        self.c.modify_volume.assert_not_called()
        self.c.run_instances.assert_not_called()

    def test_readonly(self):
        self.f.control=False
        for d in [self.new,self.grow]:
            with self.assertRaises(PermissionError):
                review(self.f,d)
        self.c.describe_instances.assert_not_called()

    def test_drift(self):
        ticket=review(self.f,self.new)["ticket"]
        self.i["KeyName"]="other"
        with self.assertRaises(ValueError):
            apply_plan(self.f,ticket)
        self.assertEqual(self.c.run_instances.call_count,1)

    def test_expiry(self):
        ticket=review(self.f,self.grow)["ticket"]
        with patch("provision.time.monotonic",return_value=1e15), self.assertRaises(ValueError):
            apply_plan(self.f,ticket)

    def test_denied(self):
        self.c.modify_volume.side_effect=PermissionError()
        with self.assertRaises(PermissionError):
            review(self.f,self.grow)
        self.assertIsNone(self.f.pending)

