# Lives in VAGRANT_HOME, so each test Vagrantfile stays exactly as a reader would write it.
# "vagrant up" normally needs VirtualBox or another provider before it looks for a box. The runner has none, so this small
# provider stands in: it runs Vagrant's own box step (HandleBox) and stops there. It creates no machine.
# Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
class LabProvider < Vagrant.plugin("2", :provider)
  def self.usable?(raise_error = false)
    true
  end

  def initialize(machine)
    @machine = machine
  end

  def action(name)
    return nil unless name == :up
    Vagrant::Action::Builder.new.tap { |b| b.use Vagrant::Action::Builtin::HandleBox }
  end

  def state
    Vagrant::MachineState.new(:not_created, "not created", "This provider creates no machine.")
  end
end

class LabPlugin < Vagrant.plugin("2")
  name "lab provider"
  # the kind of box to look for, as VirtualBox or libvirt would ask for it
  provider(:lab, box_format: ENV.fetch("LAB_BOX_FORMAT", "virtualbox"), priority: 100) { LabProvider }
end
