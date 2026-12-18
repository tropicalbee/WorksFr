==============
NumPy Tutorial
==============

A short walk through arrays.

Install
-------

.. code-block:: bash

    pip install numpy

Arrays
------

.. code-block:: python
    :linenos:

    import numpy as np

    a = np.arange(6).reshape(2, 3)
    for row in a:
        print(row)

Try it in a shell::

    import numpy as np
    print(np.zeros(3))

Interactive session:

>>> import numpy as np
>>> np.ones(2)
array([1., 1.])

That is all.
