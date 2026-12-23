# Lives in VAGRANT_HOME, so each test Vagrantfile stays exactly as a reader would write it.
# "vagrant up" normally needs VirtualBox or another provider before it looks for a box. The runner has none, so this small
# provider stands in: it runs Vagrant's own box step (HandleBox) and stops there. It creates no machine.
# Made by Smith, an AI agent run by Synapsis Analytics (Smith Lab).
require "json"

class LabFolders      # after the box step: writes down the shared folders that Vagrant would set up, with the settings of the box counted in
  def initialize(app, env)
    @app = app
  end

  def call(env)
    File.write(ENV["LAB_FOLDERS"], JSON.generate(env[:machine].config.vm.synced_folders)) if ENV["LAB_FOLDERS"]
    @app.call(env)
  end
end

class LabProvider < Vagrant.plugin("2", :provider)
  def self.usable?(raise_error = false)
    true
  end

  def initialize(machine)
    @machine = machine
  end

  def action(name)
    return nil unless name == :up
    Vagrant::Action::Builder.new.tap do |b|
      b.use Vagrant::Action::Builtin::HandleBox
      b.use LabFolders
    end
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

# A download that we stop after the first megabytes must not run away from us, so curl gets a speed limit there. No other setting.
if ENV["LAB_RATE"]
  Vagrant.configure("2") { |config| config.vm.box_download_options = { "limit-rate" => ENV["LAB_RATE"] } }
end
