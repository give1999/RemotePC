package com.remotepc.client

import android.content.Context
import android.graphics.Matrix
import android.graphics.PointF
import android.graphics.RectF
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import androidx.appcompat.widget.AppCompatImageView
import kotlin.math.sqrt

class ZoomableImageView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : AppCompatImageView(context, attrs, defStyleAttr) {

    private val mMatrix = Matrix()
    private val mSavedMatrix = Matrix()

    private enum class State { NONE, DRAG, ZOOM }
    private var mState = State.NONE

    private val mStartPoint = PointF()
    private val mMidPoint = PointF()
    private var mOldDist = 1f

    private var mScaleDetector: ScaleGestureDetector? = null
    private var mScaleFactor = 1f
    private val mMaxScale = 5f
    private val mMinScale = 1f

    private val mMatrixValues = FloatArray(9)
    private var mIsInitialized = false
    private var mLastImageWidth = 0
    private var mLastImageHeight = 0

    var onSingleTapOrDragListener: OnTouchListener? = null

    init {
        scaleType = ScaleType.MATRIX
        mScaleDetector = ScaleGestureDetector(context, ScaleListener())
    }

    private inner class ScaleListener : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(detector: ScaleGestureDetector): Boolean {
            val scale = detector.scaleFactor
            val nextScale = mScaleFactor * scale
            if (nextScale in mMinScale..mMaxScale) {
                mScaleFactor = nextScale
                mMatrix.postScale(scale, scale, detector.focusX, detector.focusY)
                limitDragAndScale()
                imageMatrix = mMatrix
            }
            return true
        }
    }

    fun resetZoom() {
        mMatrix.reset()
        mScaleFactor = 1f
        mIsInitialized = false
        updateImageMatrixIfNeeded()
        imageMatrix = mMatrix
    }

    private fun limitDragAndScale() {
        mMatrix.getValues(mMatrixValues)
        val viewWidth = width.toFloat()
        val viewHeight = height.toFloat()

        val drawable = drawable ?: return
        val imgWidth = drawable.intrinsicWidth.toFloat()
        val imgHeight = drawable.intrinsicHeight.toFloat()

        if (imgWidth <= 0 || imgHeight <= 0) return

        val rect = RectF(0f, 0f, imgWidth, imgHeight)
        mMatrix.mapRect(rect)

        var dx = 0f
        var dy = 0f

        if (rect.width() <= viewWidth) {
            dx = (viewWidth - rect.width()) / 2f - rect.left
        } else {
            if (rect.left > 0) dx = -rect.left
            if (rect.right < viewWidth) dx = viewWidth - rect.right
        }

        if (rect.height() <= viewHeight) {
            dy = (viewHeight - rect.height()) / 2f - rect.top
        } else {
            if (rect.top > 0) dy = -rect.top
            if (rect.bottom < viewHeight) dy = viewHeight - rect.bottom
        }

        mMatrix.postTranslate(dx, dy)
    }

    private fun initializeMatrix() {
        val drawable = drawable ?: return
        val viewWidth = width.toFloat()
        val viewHeight = height.toFloat()
        if (viewWidth <= 0 || viewHeight <= 0) return

        val imgWidth = drawable.intrinsicWidth.toFloat()
        val imgHeight = drawable.intrinsicHeight.toFloat()
        if (imgWidth <= 0 || imgHeight <= 0) return

        mMatrix.reset()
        val scaleX = viewWidth / imgWidth
        val scaleY = viewHeight / imgHeight
        val scale = Math.min(scaleX, scaleY)

        mMatrix.postScale(scale, scale)
        val dx = (viewWidth - imgWidth * scale) / 2f
        val dy = (viewHeight - imgHeight * scale) / 2f
        mMatrix.postTranslate(dx, dy)
        imageMatrix = mMatrix
        mScaleFactor = scale
        mIsInitialized = true
    }

    private fun updateImageMatrixIfNeeded() {
        val drawable = drawable ?: return
        val w = drawable.intrinsicWidth
        val h = drawable.intrinsicHeight
        if (w <= 0 || h <= 0) return

        if (w != mLastImageWidth || h != mLastImageHeight || !mIsInitialized) {
            mLastImageWidth = w
            mLastImageHeight = h
            initializeMatrix()
        }
    }

    override fun setFrame(l: Int, t: Int, r: Int, b: Int): Boolean {
        val changed = super.setFrame(l, t, r, b)
        initializeMatrix()
        return changed
    }

    override fun setImageDrawable(drawable: android.graphics.drawable.Drawable?) {
        super.setImageDrawable(drawable)
        updateImageMatrixIfNeeded()
        imageMatrix = mMatrix
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        mScaleDetector?.onTouchEvent(event)

        val drawable = drawable ?: return super.onTouchEvent(event)
        val imgWidth = drawable.intrinsicWidth.toFloat()
        val imgHeight = drawable.intrinsicHeight.toFloat()
        if (imgWidth <= 0 || imgHeight <= 0) return super.onTouchEvent(event)

        val action = event.action and MotionEvent.ACTION_MASK

        if (event.pointerCount >= 2) {
            // Multitouch: zoom and pan
            when (action) {
                MotionEvent.ACTION_POINTER_DOWN -> {
                    mOldDist = spacing(event)
                    if (mOldDist > 10f) {
                        mSavedMatrix.set(mMatrix)
                        midPoint(mMidPoint, event)
                        mState = State.ZOOM
                    }
                }
                MotionEvent.ACTION_MOVE -> {
                    if (mState == State.ZOOM) {
                        val currentX = (event.getX(0) + event.getX(1)) / 2
                        val currentY = (event.getY(0) + event.getY(1)) / 2
                        if (mStartPoint.x != 0f && mStartPoint.y != 0f) {
                            mMatrix.set(mSavedMatrix)
                            mMatrix.postTranslate(currentX - mStartPoint.x, currentY - mStartPoint.y)
                            limitDragAndScale()
                            imageMatrix = mMatrix
                        }
                    }
                }
                MotionEvent.ACTION_POINTER_UP -> {
                    mState = State.NONE
                }
            }
        } else {
            // Single touch: click/drag action
            if (event.pointerCount == 1) {
                // Map the touch point back to the image coordinates using the inverse matrix
                val invMatrix = Matrix()
                mMatrix.invert(invMatrix)
                val mappedCoords = floatArrayOf(event.x, event.y)
                invMatrix.mapPoints(mappedCoords)

                val mappedX = mappedCoords[0]
                val mappedY = mappedCoords[1]

                // Create mapped event
                val mappedEvent = MotionEvent.obtain(
                    event.downTime,
                    event.eventTime,
                    event.action,
                    mappedX,
                    mappedY,
                    event.metaState
                )

                onSingleTapOrDragListener?.onTouch(this, mappedEvent)
                mappedEvent.recycle()
            }
        }

        // Keep track of the center point between fingers for panning
        if (event.pointerCount >= 2 && action == MotionEvent.ACTION_POINTER_DOWN) {
            mStartPoint.x = (event.getX(0) + event.getX(1)) / 2
            mStartPoint.y = (event.getY(0) + event.getY(1)) / 2
            mSavedMatrix.set(mMatrix)
        }

        return true
    }

    private fun spacing(event: MotionEvent): Float {
        val x = event.getX(0) - event.getX(1)
        val y = event.getY(0) - event.getY(1)
        return sqrt((x * x + y * y).toDouble()).toFloat()
    }

    private fun midPoint(point: PointF, event: MotionEvent) {
        val x = event.getX(0) + event.getX(1)
        val y = event.getY(0) + event.getY(1)
        point.set(x / 2, y / 2)
    }
}
