# The MIT License (MIT)
#
# Copyright (c) 2015 Stany MARCEL <stanypub@gmail.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""Steam Controller gyro data plot (requires the ``plot`` extra: pyqtgraph and PySide6)"""

import struct
import time
from collections import deque

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore

from steamcontroller import SCStatus, SteamController

IMU_FIELDS = ('gpitch', 'groll', 'gyaw', 'q1', 'q2', 'q3', 'q4')
HISTORY = 10.0  # seconds of data kept on screen
GYRO_ON = (0x87153284, 0x03180000, 0x31020008, 0x07000707, 0x00301400, 0x2F010000)


def main():
    app = pg.mkQApp('Steam Controller')

    win = pg.GraphicsLayoutWidget(title='Steam Controller')
    win.resize(1000, 600)
    win.show()

    p1 = win.addPlot(name='plot1', title='Pitch')
    p2 = win.addPlot(name='plot2', title='Roll')
    p2.setYLink('plot1')
    p3 = win.addPlot(name='plot3', title='Yaw')
    p3.setYLink('plot1')
    win.nextRow()
    p4 = win.addPlot(name='plot4', title='Others', colspan=3)

    for plot, yrange in ((p1, 8000), (p2, 8000), (p3, 8000), (p4, 32767)):
        plot.addLegend()
        plot.showGrid(x=True, y=True, alpha=0.5)
        plot.setYRange(-yrange, yrange)

    curves = {
        'gpitch': p1.plot([], [], pen=(0, 2), name='vel'),
        'groll': p2.plot([], [], pen=(0, 2), name='vel'),
        'gyaw': p3.plot([], [], pen=(0, 2), name='vel'),
        'q1': p4.plot([], [], pen=(0, 4), name='1'),
        'q2': p4.plot([], [], pen=(1, 4), name='2'),
        'q3': p4.plot([], [], pen=(2, 4), name='3'),
        'q4': p4.plot([], [], pen=(3, 4), name='4'),
    }
    samples = deque()  # (timestamp, SteamControllerInput)

    def update(_, sci):
        if sci.status != SCStatus.INPUT:
            return
        now = time.time()
        samples.append((now, sci))
        while samples and now - samples[0][0] > HISTORY:
            samples.popleft()
        times = [t for t, _ in samples]
        for name in IMU_FIELDS:
            curves[name].setData(times, [getattr(s, name) for _, s in samples])

    sc = SteamController(callback=update)
    try:
        sc.handleEvents(timeout=0)
        # Enable gyro
        sc._sendControl(struct.pack('>6I', *GYRO_ON))

        # Poll USB from the Qt event loop: callbacks run in the GUI thread
        timer = QtCore.QTimer()
        timer.timeout.connect(lambda: sc.handleEvents(timeout=0))
        timer.start(5)
        app.exec()
    except KeyboardInterrupt:
        pass
    finally:
        sc.close()
    print('Bye')


if __name__ == '__main__':
    main()
