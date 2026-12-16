#!/usr/bin/env python3
##############################################################################
## This file is part of 'PGP PCIe APP DEV'.
## It is subject to the license terms in the LICENSE.txt file found in the
## top-level directory of this distribution and at:
##    https://confluence.slac.stanford.edu/display/ppareg/LICENSE.html.
## No part of 'PGP PCIe APP DEV', including this file,
## may be copied, modified, propagated, or distributed except according to
## the terms contained in the LICENSE.txt file.
##############################################################################
# Statistical eye scan of the HTSP CAUI-4 GT lanes, on the surf eye-scan runner
# (surf.xilinx.eyescan.runEyeScan): Status, Probe, Bathtub, Eye and Margin.
#
# Lane numbering: lane = 4*link + GT lane, so lanes 0-3 are Lane[0] (QSFP[0])
# GtDrp[0:3] and lanes 4-7 are Lane[1] (QSFP[1]) GtDrp[0:3].
#
# --resetHook RxReset pulses the HtspAxiL RxReset, which re-initializes the
# whole CAUI-4 link (all four GT lanes, RX and TX), so the lanes of one link
# scan one at a time. --resetHook EyeScanReset pulses the per-lane GT
# EYESCANRESET instead, which lets the lanes scan in parallel; the link still
# drops briefly at each reset or re-arm.
#
# Example (from the software/ directory):
#   python scripts/HtspEyeScan.py --mode Status
#   python scripts/HtspEyeScan.py --mode Eye --lanes 0-3
##############################################################################
import setupLibPaths  # noqa: F401 (adds the python/ paths)

import argparse
import sys

import surf.protocols.htsp as htsp
import surf.xilinx.eyescan as es

import pgp_pcie_apps

#################################################################

def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dev",
        type     = str,
        required = False,
        default  = '/dev/datadev_0',
        help     = "path to device",
    )

    parser.add_argument(
        "--boardType",
        type     = str,
        required = False,
        default  = None,
        help     = "define the type of PCIe card, used to select I2C mapping. Options: [none or XilinxVariumC1100, XilinxAlveoU200, etc]",
    )

    parser.add_argument(
        "--resetHook",
        type     = str,
        required = False,
        default  = 'RxReset',
        choices  = ['RxReset', 'EyeScanReset'],
        help     = "RX reset that arms the eye-scan sampler: RxReset (whole link, lanes of one link scan one at a time) or EyeScanReset (per GT lane)",
    )

    es.addEyeScanArguments(parser)
    # CAUI-4 GT lanes: 25.78125 Gb/s, LPM equalizer; --parallel follows the reset hook unless given
    parser.set_defaults(lineRate=pgp_pcie_apps.HtspRoot.GT_LINE_RATE, equalizer='lpm', parallel=None)
    args = parser.parse_args()
    if args.parallel is None:
        args.parallel = (args.resetHook == 'EyeScanReset')

    numGt   = pgp_pcie_apps.HtspRoot.NUM_GT
    numLane = pgp_pcie_apps.HtspRoot.NUM_LANE * numGt

    # Checks the arguments and creates the run folder before the card is touched
    plan = es.prepareEyeScan(args, numLane)

    #################################################################

    # No SW PRBS traffic, no polling and no read at start
    with pgp_pcie_apps.HtspRoot(
        dev         = args.dev,
        numVc       = 1,
        swPrbs      = False,
        boardType   = args.boardType,
        eyeScanHook = args.resetHook,
        pollEn      = False,
        initRead    = False,
    ) as root:
        # Lanes of the links this endpoint owns (a bifurcated endpoint owns one)
        lanes = []
        for link in range(pgp_pcie_apps.HtspRoot.NUM_LANE):
            if not root.Lane[link].enable.get():
                continue
            linkAdapter = htsp.HtspEyeScanLink(root.Lane[link], sharedReset=(args.resetHook == 'RxReset'))
            for i in range(numGt):
                lanes.append(es.EyeScanLane(numGt*link + i, root.Gt[link].GtDrp[i], linkAdapter))

        return es.runEyeScan(
            args,
            plan,
            lanes,
            version   = root.AxiPcieCore.AxiVersion,
            extraMeta = {
                'traffic'   : f'{args.traffic} swPrbs=False',
                'resetHook' : args.resetHook,
                'laneMap'   : 'lane = 4*link + GT lane',
            },
        )

#################################################################

if __name__ == "__main__":
    sys.exit(main())
