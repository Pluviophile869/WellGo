import cv2
import numpy as np
import mediapipe as mp



import json
import os
from tqdm import tqdm
from scipy.spatial.distance import euclidean
from scipy.signal import butter, filtfilt
from scipy.interpolate import interp1d
from fastdtw import fastdtw
import matplotlib
matplotlib.use('Agg')   # 强制使用无GUI后端
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
import warnings

warnings.filterwarnings('ignore')

# 初始化MediaPipe
mp_pose = mp.solutions.pose
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

# 设置中文字体（Windows系统）
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'KaiTi']  # 依次尝试这些字体
plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题


class VideoPoseProcessor:
    def __init__(self, model_complexity=2):
        """初始化姿态处理器

        Args:
            model_complexity: 模型复杂度 (0:轻量, 1:中等, 2:重量级)
        """
        self.pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=model_complexity,
            enable_segmentation=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

        # 姿态关键点名称映射
        self.landmark_names = [
            "nose", "left_eye_inner", "left_eye", "left_eye_outer",
            "right_eye_inner", "right_eye", "right_eye_outer", "left_ear",
            "right_ear", "mouth_left", "mouth_right", "left_shoulder",
            "right_shoulder", "left_elbow", "right_elbow", "left_wrist",
            "right_wrist", "left_pinky", "right_pinky", "left_index",
            "right_index", "left_thumb", "right_thumb", "left_hip",
            "right_hip", "left_knee", "right_knee", "left_ankle",
            "right_ankle", "left_heel", "right_heel", "left_foot_index",
            "right_foot_index"
        ]

        # 关节连接定义 (用于角度计算)
        self.joint_connections = {
            'left_elbow': [11, 13, 15],  # 左肩, 左肘, 左腕
            'right_elbow': [12, 14, 16],  # 右肩, 右肘, 右腕
            'left_shoulder': [13, 11, 23],  # 左肘, 左肩, 左髋
            'right_shoulder': [14, 12, 24],  # 右肘, 右肩, 右髋
            'left_hip': [11, 23, 25],  # 左肩, 左髋, 左膝
            'right_hip': [12, 24, 26],  # 右肩, 右髋, 右膝
            'left_knee': [23, 25, 27],  # 左髋, 左膝, 左踝
            'right_knee': [24, 26, 28],  # 右髋, 右膝, 右踝
            'left_ankle': [25, 27, 31],  # 左膝, 左踝, 左脚尖
            'right_ankle': [26, 28, 32]  # 右膝, 右踝, 右脚尖
        }

    def process_video_with_annotation(self, input_video_path, output_video_path, output_json_path=None):
        """处理视频，生成标注视频并保存姿态数据"""
        import cv2
        from tqdm import tqdm

        cap = cv2.VideoCapture(input_video_path)
        if not cap.isOpened():
            raise ValueError(f"无法打开视频文件: {input_video_path}")

        # 获取视频属性
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        if not fps or fps <= 0 or fps > 120:
            fps = 30.0

        # 尝试多种编码器，优先兼容移动端 Safari 的 H.264
        codec_options = [
            ('avc1', '.mp4'),
            ('H264', '.mp4'),
            ('mp4v', '.mp4'),
            ('XVID', '.avi'),
        ]
        out = None
        actual_output_path = output_video_path
        for codec, ext in codec_options:
            base_path = os.path.splitext(output_video_path)[0]
            candidate_path = base_path + ext
            fourcc = cv2.VideoWriter_fourcc(*codec)
            writer = cv2.VideoWriter(candidate_path, fourcc, fps, (width, height))
            if writer.isOpened():
                out = writer
                actual_output_path = candidate_path
                print(f"  参考视频标注使用编码器: {codec} -> {candidate_path}")
                break
            writer.release()

        if out is None:
            raise RuntimeError('无法创建视频输出（本机 OpenCV 编码器不可用）')

        pose_data = []  # 存储每帧的姿态

        for frame_idx in tqdm(range(total_frames), desc="Processing video"):
            ret, frame = cap.read()
            if not ret:
                break

            # 处理单帧，得到标注图像和关键点
            landmarks, annotated_frame = self.process_frame(frame)

            # 写入标注帧
            out.write(annotated_frame)

            # 保存关键点数据（转换为可序列化格式）
            frame_data = {
                'frame': frame_idx,
                'landmarks': landmarks,  # landmarks 已经是列表 of dict
                'angles': self.calculate_joint_angles(landmarks) if landmarks else None
            }
            pose_data.append(frame_data)

        cap.release()
        out.release()
        cv2.destroyAllWindows()

        if actual_output_path != output_video_path and os.path.exists(actual_output_path):
            if os.path.exists(output_video_path):
                os.remove(output_video_path)
            os.rename(actual_output_path, output_video_path)

        # 保存姿态数据JSON
        if output_json_path:
            with open(output_json_path, 'w', encoding='utf-8') as f:
                json.dump(pose_data, f, indent=2, ensure_ascii=False)

        return pose_data

    def process_video(self, input_video_path, output_video_path=None, output_json_path=None):
        """处理视频并输出标注视频和姿态数据

        Args:
            input_video_path: 输入视频文件路径
            output_video_path: 输出标注视频路径（可选）
            output_json_path: 输出姿态JSON文件路径（可选）

        Returns:
            tuple: (姿态数据, 视频信息)
        """
        print("原始路径 repr:", repr(input_video_path))

        input_video_path = input_video_path.strip()
        input_video_path = os.path.abspath(input_video_path)

        print("修正后路径:", input_video_path)
        print("文件是否存在:", os.path.exists(input_video_path))
        # 检查输入文件
        if not os.path.exists(input_video_path):
            raise FileNotFoundError(f"输入视频文件不存在: {input_video_path}")

        # 打开视频文件
     
        print("最终传入的视频路径:", input_video_path)
        print("文件是否存在:", os.path.exists(input_video_path))

        cap = cv2.VideoCapture(input_video_path)
        if not cap.isOpened():
            raise ValueError(f"无法打开视频文件: {input_video_path}")

        # 获取视频信息
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        if fps == 0:  # 如果无法获取fps，设置默认值
            fps = 30
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        print(f"视频信息:")
        print(f"  分辨率: {width}x{height}")
        print(f"  帧率: {fps} FPS")
        print(f"  总帧数: {total_frames}")

        # 初始化输出视频写入器
        video_writer = None
        if output_video_path:
            # 创建输出目录（如果不存在）
            output_dir = os.path.dirname(output_video_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)

            # 尝试不同的编码器以确保视频可播放
            codec_options = [
                ('mp4v', '.mp4'),  # MPEG-4编码，通常兼容性好
                ('avc1', '.mp4'),  # H.264编码
                ('XVID', '.avi'),  # 如果mp4不行，尝试avi格式
                ('MJPG', '.avi')  # Motion-JPEG编码
            ]

            video_writer = None
            for codec, ext in codec_options:
                # 确保文件扩展名匹配编码器
                if not output_video_path.endswith(ext):
                    base_path = os.path.splitext(output_video_path)[0]
                    current_output_path = base_path + ext
                else:
                    current_output_path = output_video_path

                fourcc = cv2.VideoWriter_fourcc(*codec)
                temp_writer = cv2.VideoWriter(
                    current_output_path,
                    fourcc,
                    fps,
                    (width, height)
                )

                if temp_writer.isOpened():
                    video_writer = temp_writer
                    output_video_path = current_output_path  # 更新为实际使用的路径
                    print(f"  使用编码器: {codec}")
                    print(f"  输出文件: {output_video_path}")
                    break
                else:
                    print(f"  编码器 {codec} 不可用，尝试下一个...")

            if video_writer is None:
                print("警告: 无法创建视频写入器，将不输出视频文件")

        # 存储姿态数据
        pose_data = {
            "video_info": {
                "fps": fps,
                "width": width,
                "height": height,
                "total_frames": total_frames,
                "input_path": input_video_path,
                "output_path": output_video_path if video_writer else None
            },
            "frames": [],
            "landmark_names": self.landmark_names,
            "joint_angles": {}  # 存储关节角度数据
        }

        frame_count = 0
        frames_with_pose = 0

        # 使用进度条
        print(f"开始处理视频...")
        if total_frames > 0:
            pbar = tqdm(total=total_frames, desc="处理进度")
        else:
            pbar = None
            print("警告: 无法确定视频总帧数，进度条不可用")

        # 存储每一帧的关节角度
        joint_angle_sequences = {joint: [] for joint in self.joint_connections.keys()}

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1

            # 处理当前帧
            frame_data, annotated_frame = self.process_frame(frame)

            # 计算关节角度
            if frame_data:
                frame_joint_angles = self.calculate_joint_angles(frame_data)
                for joint, angle in frame_joint_angles.items():
                    joint_angle_sequences[joint].append(angle)
            else:
                for joint in self.joint_connections.keys():
                    joint_angle_sequences[joint].append(None)

            # 添加帧信息到数据
            frame_info = {
                "frame_number": frame_count,
                "landmarks": frame_data,
                "joint_angles": frame_joint_angles if frame_data else {}
            }
            pose_data["frames"].append(frame_info)

            if frame_data:  # 如果检测到姿态
                frames_with_pose += 1

            # 写入输出视频
            if video_writer and annotated_frame is not None:
                # 确保帧的尺寸正确
                if annotated_frame.shape[1] != width or annotated_frame.shape[0] != height:
                    annotated_frame = cv2.resize(annotated_frame, (width, height))
                video_writer.write(annotated_frame)

            if pbar:
                pbar.update(1)
                # 每100帧更新一次状态
                if frame_count % 100 == 0:
                    pbar.set_postfix({
                        "检测到姿态的帧": f"{frames_with_pose}/{frame_count}"
                    })

        if pbar:
            pbar.close()

        # 存储关节角度序列
        pose_data["joint_angles"] = joint_angle_sequences

        # 释放资源
        cap.release()
        if video_writer:
            video_writer.release()
            print(f"视频文件已保存: {output_video_path}")

        # 保存姿态数据到JSON文件
        if output_json_path:
            self.save_pose_data(pose_data, output_json_path)

        print(f"\n处理完成!")
        print(f"  处理总帧数: {frame_count}")
        print(f"  检测到姿态的帧数: {frames_with_pose} ({frames_with_pose / max(frame_count, 1) * 100:.1f}%)")

        return pose_data

    def process_image(self, image_path, output_image_path=None, static_image_mode=True):
        """处理单张图片，返回姿态数据和标注后的图像

        Args:
            image_path: 输入图片路径
            output_image_path: 输出标注图片路径（可选）
            static_image_mode: 是否以静态图片模式处理（True 可获得更准确检测）

        Returns:
            tuple: (landmark_data, annotated_image)
        """
        import cv2

        # 读取图片
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"无法读取图片: {image_path}")

        # 若需要静态模式，重新初始化Pose（不跟踪）
        if static_image_mode:
            # 保存原pose对象
            old_pose = self.pose
            # 创建静态模式的pose
            self.pose = mp_pose.Pose(
                static_image_mode=True,
                model_complexity=2,  # 假设属性存在，否则需要存储
                enable_segmentation=False,
                min_detection_confidence=0.5
            )

        # 调用process_frame处理单帧
        landmark_data, annotated_image = self.process_frame(image)

        # 恢复原pose对象
        if static_image_mode:
            self.pose.close()
            self.pose = old_pose

        # 保存标注图片
        if output_image_path:
            os.makedirs(os.path.dirname(output_image_path), exist_ok=True)
            cv2.imwrite(output_image_path, annotated_image)

        return landmark_data, annotated_image

    def process_frame(self, frame):
        """处理单帧图像

        Args:
            frame: 输入图像帧

        Returns:
            tuple: (姿态数据, 标注后的图像帧)
        """
        # 创建原始帧的副本用于标注
        annotated_frame = frame.copy()

        # 转换颜色空间
        image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image_rgb.flags.writeable = False

        # 姿态检测
        results = self.pose.process(image_rgb)

        # 转换回BGR用于显示
        image_rgb.flags.writeable = True

        landmark_data = []

        if results.pose_landmarks:
            # 在图像上绘制骨架
            mp_drawing.draw_landmarks(
                annotated_frame,
                results.pose_landmarks,
                mp_pose.POSE_CONNECTIONS,
                landmark_drawing_spec=mp_drawing_styles.get_default_pose_landmarks_style()
            )

            # 提取关键点数据
            for idx, landmark in enumerate(results.pose_landmarks.landmark):
                h, w, _ = frame.shape

                landmark_info = {
                    "name": self.landmark_names[idx] if idx < len(self.landmark_names) else f"landmark_{idx}",
                    "x": float(landmark.x),
                    "y": float(landmark.y),
                    "z": float(landmark.z) if hasattr(landmark, 'z') else 0.0,
                    "visibility": float(landmark.visibility) if hasattr(landmark, 'visibility') else 0.0,
                    "pixel_x": int(landmark.x * w),
                    "pixel_y": int(landmark.y * h)
                }
                landmark_data.append(landmark_info)

            # 在图像上显示关键关节角度
            joint_angles = self.calculate_joint_angles(landmark_data)
            self.draw_joint_angles(annotated_frame, joint_angles)

        return landmark_data, annotated_frame

    def calculate_joint_angles(self, landmarks):
        """计算关节角度

        Args:
            landmarks: 关键点数据列表

        Returns:
            dict: 关节角度字典
        """
        joint_angles = {}

        for joint_name, joint_indices in self.joint_connections.items():
            if len(landmarks) > max(joint_indices):
                # 获取三个关键点的坐标
                p1 = landmarks[joint_indices[0]]
                p2 = landmarks[joint_indices[1]]  # 顶点
                p3 = landmarks[joint_indices[2]]

                # 转换为向量
                v1 = np.array([p1['pixel_x'] - p2['pixel_x'], p1['pixel_y'] - p2['pixel_y']])
                v2 = np.array([p3['pixel_x'] - p2['pixel_x'], p3['pixel_y'] - p2['pixel_y']])

                # 计算向量夹角（角度）
                angle = self.vector_angle(v1, v2)
                joint_angles[joint_name] = angle

        return joint_angles

    def vector_angle(self, v1, v2):
        """计算两个向量之间的夹角（0-180度）

        Args:
            v1, v2: 输入向量

        Returns:
            float: 夹角角度
        """
        # 计算点积和模长
        dot_product = np.dot(v1, v2)
        norm_v1 = np.linalg.norm(v1)
        norm_v2 = np.linalg.norm(v2)

        # 防止除以零
        if norm_v1 == 0 or norm_v2 == 0:
            return 0.0

        # 计算余弦值并限制在[-1, 1]范围内
        cos_theta = dot_product / (norm_v1 * norm_v2)
        cos_theta = np.clip(cos_theta, -1.0, 1.0)

        # 计算角度
        angle = np.degrees(np.arccos(cos_theta))
        return angle

    def draw_joint_angles(self, image, joint_angles, position=(10, 30)):
        """在图像上绘制关节角度

        Args:
            image: 输入图像
            joint_angles: 关节角度字典
            position: 文字起始位置
        """
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.5
        font_color = (0, 255, 0)
        line_type = 2

        y_offset = 0
        for i, (joint, angle) in enumerate(list(joint_angles.items())[:5]):  # 只显示前5个关节
            text = f"{joint}: {angle:.1f}°"
            y = position[1] + y_offset
            cv2.putText(image, text, (position[0], y), font, font_scale, font_color, line_type)
            y_offset += 25

    def save_pose_data(self, pose_data, output_path):
        """保存姿态数据到JSON文件

        Args:
            pose_data: 姿态数据字典
            output_path: 输出JSON文件路径
        """
        # 创建输出目录（如果不存在）
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)

        # 保存到JSON文件
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(pose_data, f, indent=2, ensure_ascii=False)

        print(f"姿态数据已保存到: {output_path}")
        return output_path

    def cleanup(self):
        """清理资源"""
        self.pose.close()


class MovementEvaluator:
    """运动评估器，用于比较用户和标准视频的姿态"""

    def __init__(self, standard_data, user_data, exercise_type="squat"):
        """初始化评估器

        Args:
            standard_data: 标准视频的姿态数据
            user_data: 用户视频的姿态数据
            exercise_type: 运动类型 (squat, pushup, lunge, etc.)
        """
        self.standard_data = standard_data
        self.user_data = user_data
        self.exercise_type = exercise_type

        # 运动类型特定的关节权重
        self.joint_weights = self.get_joint_weights(exercise_type)

        # 预处理角度序列
        self.std_angles = self.preprocess_angles(standard_data["joint_angles"])
        self.usr_angles = self.preprocess_angles(user_data["joint_angles"])

        # 时间对齐
        self.std_aligned, self.usr_aligned = self.time_align_sequences()

        # 评估结果
        self.evaluation_results = {}

    def get_joint_weights(self, exercise_type):
        """根据运动类型获取关节权重

        Args:
            exercise_type: 运动类型

        Returns:
            dict: 关节权重字典
        """
        # 默认权重
        weights = {
            'left_elbow': 1.0, 'right_elbow': 1.0,
            'left_shoulder': 1.0, 'right_shoulder': 1.0,
            'left_hip': 1.0, 'right_hip': 1.0,
            'left_knee': 1.0, 'right_knee': 1.0,
            'left_ankle': 1.0, 'right_ankle': 1.0
        }

        # 根据运动类型调整权重
        exercise_type = exercise_type.lower()

        if exercise_type == "squat":
            weights['left_knee'] = 2.0
            weights['right_knee'] = 2.0
            weights['left_hip'] = 1.5
            weights['right_hip'] = 1.5
            weights['left_ankle'] = 1.2
            weights['right_ankle'] = 1.2

        elif exercise_type == "pushup":
            weights['left_elbow'] = 2.0
            weights['right_elbow'] = 2.0
            weights['left_shoulder'] = 1.5
            weights['right_shoulder'] = 1.5

        elif exercise_type == "lunge":
            weights['left_knee'] = 2.0
            weights['right_knee'] = 2.0
            weights['left_hip'] = 1.5
            weights['right_hip'] = 1.5

        elif exercise_type == "dance" or exercise_type == "科目三":
            # 跳舞运动权重配置：注重全身协调性和节奏感
            print(f"使用跳舞运动权重配置: {exercise_type}")
            weights.update({
                # 上肢权重增加（手臂动作重要）
                'left_elbow': 1.8,
                'right_elbow': 1.8,
                'left_shoulder': 1.6,
                'right_shoulder': 1.6,

                # 核心躯干权重（身体协调性）
                'left_hip': 2.0,  # 髋部摆动重要
                'right_hip': 2.0,

                # 下肢权重（脚步和节奏）
                'left_knee': 1.8,
                'right_knee': 1.8,
                'left_ankle': 1.5,  # 脚踝动作
                'right_ankle': 1.5
            })

        # 归一化权重
        total_weight = sum(weights.values())
        for joint in weights:
            weights[joint] /= total_weight / len(weights)

        return weights

    def preprocess_angles(self, angle_sequences):
        """预处理角度序列：填充缺失值并滤波

        Args:
            angle_sequences: 原始角度序列

        Returns:
            dict: 预处理后的角度序列
        """
        processed = {}

        for joint, angles in angle_sequences.items():
            if angles:
                # 转换为numpy数组
                angles_array = np.array(angles, dtype=np.float32)

                # 处理缺失值 (None)
                mask = np.isnan(angles_array)
                if np.any(mask):
                    # 使用线性插值填充缺失值
                    indices = np.arange(len(angles_array))
                    angles_array[mask] = np.interp(indices[mask], indices[~mask], angles_array[~mask])

                # 应用低通滤波器去除噪声
                if len(angles_array) > 10:
                    angles_array = self.butter_lowpass_filter(angles_array, cutoff=5.0, fs=30.0)

                processed[joint] = angles_array

        return processed

    def butter_lowpass_filter(self, data, cutoff=5.0, fs=30.0, order=4):
        """应用巴特沃斯低通滤波器

        Args:
            data: 输入数据
            cutoff: 截止频率
            fs: 采样频率
            order: 滤波器阶数

        Returns:
            ndarray: 滤波后的数据
        """
        nyquist = 0.5 * fs
        normal_cutoff = cutoff / nyquist
        b, a = butter(order, normal_cutoff, btype='low', analog=False)
        y = filtfilt(b, a, data)
        return y

    def time_align_sequences(self):
        """时间对齐两个序列（使用DTW或插值）

        Returns:
            tuple: (对齐后的标准序列, 对齐后的用户序列)
        """
        std_aligned = {}
        usr_aligned = {}

        for joint in self.std_angles.keys():
            if joint in self.usr_angles:
                std_seq = self.std_angles[joint]
                usr_seq = self.usr_angles[joint]

                # 如果序列长度不同，使用动态时间规整对齐
                if len(std_seq) != len(usr_seq):
                    std_seq_2d = std_seq.reshape(-1, 1)
                    usr_seq_2d = usr_seq.reshape(-1, 1)

                    # 使用fastdtw进行对齐
                    distance, path = fastdtw(std_seq_2d, usr_seq_2d, dist=euclidean)

                    # 根据路径对齐序列
                    std_aligned_seq = np.zeros(len(path))
                    usr_aligned_seq = np.zeros(len(path))

                    for i, (std_idx, usr_idx) in enumerate(path):
                        std_aligned_seq[i] = std_seq[std_idx] if std_idx < len(std_seq) else std_seq[-1]
                        usr_aligned_seq[i] = usr_seq[usr_idx] if usr_idx < len(usr_seq) else usr_seq[-1]

                    std_aligned[joint] = std_aligned_seq
                    usr_aligned[joint] = usr_aligned_seq
                else:
                    std_aligned[joint] = std_seq
                    usr_aligned[joint] = usr_seq

        return std_aligned, usr_aligned

    def evaluate_movement(self):
        """执行完整的运动评估

        Returns:
            dict: 评估结果
        """
        print("=" * 60)
        print(f"开始评估 {self.exercise_type} 运动")
        print("=" * 60)

        # 评估四个维度
        standardization_score, standardization_details = self.evaluate_standardization()
        rhythm_score, rhythm_details = self.evaluate_rhythm()
        fluency_score, fluency_details = self.evaluate_fluency()
        power_score, power_details = self.evaluate_power_control()

        # 计算综合得分（可调整权重）
        weights = {
            'standardization': 0.35,
            'rhythm': 0.25,
            'fluency': 0.20,
            'power': 0.20
        }

        overall_score = (
                standardization_score * weights['standardization'] +
                rhythm_score * weights['rhythm'] +
                fluency_score * weights['fluency'] +
                power_score * weights['power']
        )

        # 构建评估结果
        self.evaluation_results = {
            'overall_score': overall_score,
            'dimension_scores': {
                'standardization': standardization_score,
                'rhythm': rhythm_score,
                'fluency': fluency_score,
                'power': power_score
            },
            'details': {
                'standardization': standardization_details,
                'rhythm': rhythm_details,
                'fluency': fluency_details,
                'power': power_details
            },
            'exercise_type': self.exercise_type,
            'joint_weights': self.joint_weights
        }

        return self.evaluation_results

    def evaluate_standardization(self):
        """评估动作规范性：关节角度与标准动作的相似度

        Returns:
            tuple: (总得分, 详细得分)
        """
        print("\n评估动作规范性...")

        joint_scores = {}
        total_weighted_score = 0
        total_weight = 0

        for joint in self.std_aligned.keys():
            if joint in self.usr_aligned:
                std_seq = self.std_aligned[joint]
                usr_seq = self.usr_aligned[joint]

                # 计算均方根误差 (RMSE)
                rmse = np.sqrt(np.mean((std_seq - usr_seq) ** 2))

                # 将RMSE转换为分数 (0-100分)
                # 对于角度，通常RMSE在0-30度之间，我们设置30度为0分
                max_rmse = 30.0
                score = max(0, 100 - (rmse / max_rmse * 100))

                # 应用关节权重
                weight = self.joint_weights.get(joint, 1.0)
                weighted_score = score * weight

                joint_scores[joint] = {
                    'score': score,
                    'weighted_score': weighted_score,
                    'rmse': rmse,
                    'weight': weight
                }

                total_weighted_score += weighted_score
                total_weight += weight

        # 计算加权平均分
        standardization_score = total_weighted_score / total_weight if total_weight > 0 else 0

        # 显示结果
        print(f"  动作规范性得分: {standardization_score:.1f}/100")
        for joint, scores in list(joint_scores.items())[:3]:  # 只显示前3个关节
            print(f"    {joint}: {scores['score']:.1f}分 (RMSE: {scores['rmse']:.1f}°)")

        return standardization_score, joint_scores

    def evaluate_rhythm(self):
        """评估节奏匹配度：动作时间序列的同步性

        Returns:
            tuple: (总得分, 详细得分)
        """
        print("\n评估节奏匹配度...")

        # 计算主要关节的角度变化率（角速度）
        primary_joints = ['left_knee', 'right_knee', 'left_hip', 'right_hip']
        rhythm_scores = {}

        for joint in primary_joints:
            if joint in self.std_aligned and joint in self.usr_aligned:
                std_seq = self.std_aligned[joint]
                usr_seq = self.usr_aligned[joint]

                # 计算角速度（一阶差分）
                std_velocity = np.diff(std_seq)
                usr_velocity = np.diff(usr_seq)

                # 计算角速度的相关系数
                if len(std_velocity) > 1 and len(usr_velocity) > 1:
                    # 确保长度相同
                    min_len = min(len(std_velocity), len(usr_velocity))
                    std_vel = std_velocity[:min_len]
                    usr_vel = usr_velocity[:min_len]

                    # 计算相关系数
                    correlation = np.corrcoef(std_vel, usr_vel)[0, 1]

                    # 处理NaN值
                    if np.isnan(correlation):
                        correlation = 0

                    # 将相关系数转换为分数 (-1到1映射到0-100分)
                    score = max(0, (correlation + 1) / 2 * 100)

                    rhythm_scores[joint] = {
                        'score': score,
                        'correlation': correlation,
                        'velocity_similarity': score
                    }

        # 计算平均节奏得分
        if rhythm_scores:
            rhythm_score = np.mean([s['score'] for s in rhythm_scores.values()])
        else:
            rhythm_score = 0

        print(f"  节奏匹配度得分: {rhythm_score:.1f}/100")

        return rhythm_score, rhythm_scores

    def evaluate_fluency(self):
        """评估动作流畅性：角度变化的平滑度

        Returns:
            tuple: (总得分, 详细得分)
        """
        print("\n评估动作流畅性...")

        joint_scores = {}

        for joint in self.usr_angles.keys():
            angles = self.usr_angles[joint]

            if len(angles) > 5:
                # 计算角速度（一阶差分）
                velocity = np.diff(angles)

                # 计算角加速度（二阶差分）
                acceleration = np.diff(velocity)

                if len(acceleration) > 0:
                    # 计算加速度的标准差（越小越平滑）
                    accel_std = np.std(acceleration)

                    # 计算加速度变化的平均绝对值（jerk，越小越流畅）
                    jerk = np.mean(np.abs(np.diff(acceleration))) if len(acceleration) > 1 else 0

                    # 将流畅度转换为分数
                    # 对于角度加速度，通常std在0-50之间
                    max_accel_std = 50.0
                    max_jerk = 100.0

                    accel_score = max(0, 100 - (accel_std / max_accel_std * 100))
                    jerk_score = max(0, 100 - (jerk / max_jerk * 100))

                    # 综合流畅度得分
                    fluency_score = 0.7 * accel_score + 0.3 * jerk_score

                    joint_scores[joint] = {
                        'score': fluency_score,
                        'acceleration_std': accel_std,
                        'jerk': jerk,
                        'accel_score': accel_score,
                        'jerk_score': jerk_score
                    }

        # 计算加权平均流畅度得分
        if joint_scores:
            total_weighted_score = 0
            total_weight = 0

            for joint, scores in joint_scores.items():
                weight = self.joint_weights.get(joint, 1.0)
                total_weighted_score += scores['score'] * weight
                total_weight += weight

            fluency_score = total_weighted_score / total_weight if total_weight > 0 else 0
        else:
            fluency_score = 0

        print(f"  动作流畅性得分: {fluency_score:.1f}/100")

        return fluency_score, joint_scores

    def evaluate_power_control(self):
        """评估力量控制：运动速度和关键位置的控制

        Returns:
            tuple: (总得分, 详细得分)
        """
        print("\n评估力量控制...")

        # 对于不同运动类型，评估不同的力量控制指标
        if self.exercise_type.lower() == "squat":
            return self.evaluate_squat_power()
        elif self.exercise_type.lower() == "pushup":
            return self.evaluate_pushup_power()
        else:
            return self.evaluate_general_power()

    def evaluate_squat_power(self):
        """评估深蹲的力量控制"""
        power_scores = {}

        # 主要关注膝关节
        for side in ['left', 'right']:
            joint = f'{side}_knee'
            if joint in self.usr_angles:
                angles = self.usr_angles[joint]

                if len(angles) > 10:
                    # 计算角速度
                    velocity = np.diff(angles)

                    # 1. 评估下降和上升阶段的速度控制
                    # 找到最低点（最大屈膝角度）
                    max_angle_idx = np.argmax(angles)

                    # 下降阶段（开始到最低点）
                    if max_angle_idx > 0:
                        descent_velocity = velocity[:max_angle_idx]
                        descent_velocity_mean = np.mean(np.abs(descent_velocity))

                        # 理想下降速度：缓慢控制（速度较小）
                        ideal_descent_speed = 10  # 度/帧（假设30fps，即300度/秒）
                        descent_score = max(0, 100 - (descent_velocity_mean / ideal_descent_speed * 50))
                    else:
                        descent_score = 0

                    # 上升阶段（最低点到结束）
                    if max_angle_idx < len(velocity):
                        ascent_velocity = velocity[max_angle_idx:]
                        ascent_velocity_mean = np.mean(np.abs(ascent_velocity))

                        # 理想上升速度：有爆发力但受控
                        ideal_ascent_speed = 15  # 度/帧
                        ascent_score = max(0, 100 - abs(
                            ascent_velocity_mean - ideal_ascent_speed) / ideal_ascent_speed * 50)
                    else:
                        ascent_score = 0

                    # 2. 评估在最低点的稳定性（角度变化小）
                    # 取最低点附近的窗口
                    window_size = min(5, len(angles) - max_angle_idx - 1)
                    if window_size > 0:
                        bottom_angles = angles[max_angle_idx:max_angle_idx + window_size]
                        bottom_variance = np.var(bottom_angles)

                        # 稳定性得分（方差越小越好）
                        stability_score = max(0, 100 - bottom_variance * 10)
                    else:
                        stability_score = 0

                    # 3. 综合力量控制得分
                    power_score = 0.4 * descent_score + 0.4 * ascent_score + 0.2 * stability_score

                    power_scores[joint] = {
                        'score': power_score,
                        'descent_score': descent_score,
                        'ascent_score': ascent_score,
                        'stability_score': stability_score,
                        'descent_speed': descent_velocity_mean if 'descent_velocity_mean' in locals() else 0,
                        'ascent_speed': ascent_velocity_mean if 'ascent_velocity_mean' in locals() else 0,
                        'bottom_variance': bottom_variance if 'bottom_variance' in locals() else 0
                    }

        # 计算平均力量控制得分
        if power_scores:
            power_score = np.mean([s['score'] for s in power_scores.values()])
        else:
            power_score = 0

        print(f"  力量控制得分: {power_score:.1f}/100")

        return power_score, power_scores

    def evaluate_general_power(self):
        """评估一般运动的力量控制"""
        power_scores = {}

        for joint in ['left_elbow', 'right_elbow', 'left_knee', 'right_knee']:
            if joint in self.usr_angles:
                angles = self.usr_angles[joint]

                if len(angles) > 5:
                    # 计算角速度
                    velocity = np.diff(angles)

                    # 1. 评估速度控制（避免突然加速或减速）
                    velocity_changes = np.diff(velocity)
                    velocity_change_mean = np.mean(np.abs(velocity_changes))

                    # 变化越小，控制越好
                    change_score = max(0, 100 - velocity_change_mean * 5)

                    # 2. 评估运动范围的控制
                    angle_range = np.max(angles) - np.min(angles)

                    # 如果有标准数据，比较运动范围
                    if joint in self.std_angles:
                        std_range = np.max(self.std_angles[joint]) - np.min(self.std_angles[joint])
                        range_ratio = angle_range / std_range if std_range > 0 else 1
                        range_score = max(0, 100 - abs(range_ratio - 1) * 100)
                    else:
                        range_score = 100

                    # 3. 综合得分
                    power_score = 0.6 * change_score + 0.4 * range_score

                    power_scores[joint] = {
                        'score': power_score,
                        'change_score': change_score,
                        'range_score': range_score,
                        'velocity_change_mean': velocity_change_mean,
                        'angle_range': angle_range
                    }

        # 计算平均力量控制得分
        if power_scores:
            power_score = np.mean([s['score'] for s in power_scores.values()])
        else:
            power_score = 0

        print(f"  力量控制得分: {power_score:.1f}/100")

        return power_score, power_scores

    def generate_report(self, output_path=None):
        """生成评估报告

        Args:
            output_path: 输出报告路径（可选）

        Returns:
            str: 报告内容
        """
        if not self.evaluation_results:
            self.evaluate_movement()

        report_lines = []
        report_lines.append("=" * 70)
        report_lines.append("运动评估报告")
        report_lines.append("=" * 70)
        report_lines.append(f"运动类型: {self.exercise_type}")
        report_lines.append(f"综合得分: {self.evaluation_results['overall_score']:.1f}/100")
        report_lines.append("")

        # 各维度得分
        report_lines.append("各维度得分:")
        report_lines.append("-" * 30)
        for dimension, score in self.evaluation_results['dimension_scores'].items():
            dimension_name = {
                'standardization': '动作规范性',
                'rhythm': '节奏匹配度',
                'fluency': '动作流畅性',
                'power': '力量控制'
            }.get(dimension, dimension)

            # 添加评分条
            bar_length = 20
            filled_length = int(bar_length * score / 100)
            bar = '█' * filled_length + '░' * (bar_length - filled_length)

            report_lines.append(f"{dimension_name:10} {score:5.1f}/100 [{bar}]")

        report_lines.append("")

        # 详细分析
        report_lines.append("详细分析:")
        report_lines.append("-" * 30)

        # 动作规范性详情
        standardization_details = self.evaluation_results['details']['standardization']
        if standardization_details:
            report_lines.append("1. 动作规范性:")
            worst_joints = sorted(standardization_details.items(),
                                  key=lambda x: x[1]['score'])[:3]
            for joint, details in worst_joints:
                if details['score'] < 70:
                    report_lines.append(f"   • {joint}: 角度偏差较大 (RMSE: {details['rmse']:.1f}°)")

        # 节奏匹配度详情
        rhythm_details = self.evaluation_results['details']['rhythm']
        if rhythm_details:
            report_lines.append("\n2. 节奏匹配度:")
            for joint, details in list(rhythm_details.items())[:2]:
                correlation = details['correlation']
                if correlation < 0.5:
                    report_lines.append(f"   • {joint}: 节奏同步性较低 (相关系数: {correlation:.2f})")

        # 动作流畅性详情
        fluency_details = self.evaluation_results['details']['fluency']
        if fluency_details:
            report_lines.append("\n3. 动作流畅性:")
            worst_joints = sorted(fluency_details.items(),
                                  key=lambda x: x[1]['score'])[:2]
            for joint, details in worst_joints:
                if details['score'] < 70:
                    report_lines.append(f"   • {joint}: 动作不够平滑 (抖动指数: {details['jerk']:.1f})")

        # 力量控制详情
        power_details = self.evaluation_results['details']['power']
        if power_details:
            report_lines.append("\n4. 力量控制:")
            for joint, details in list(power_details.items())[:2]:
                if details['score'] < 70:
                    report_lines.append(f"   • {joint}: 力量控制需要改进")

        report_lines.append("")
        report_lines.append("改进建议:")
        report_lines.append("-" * 30)

        # 根据得分提供建议
        overall_score = self.evaluation_results['overall_score']

        if overall_score >= 90:
            report_lines.append("✓ 动作非常标准，继续保持！")
        elif overall_score >= 80:
            report_lines.append("✓ 动作良好，有一些细节可以改进")
            if self.evaluation_results['dimension_scores']['standardization'] < 80:
                report_lines.append("  - 专注于动作的标准性，注意关节角度")
            if self.evaluation_results['dimension_scores']['fluency'] < 80:
                report_lines.append("  - 尝试让动作更平滑，减少突然的加速")
        elif overall_score >= 70:
            report_lines.append("○ 动作基本正确，需要较多改进")
            report_lines.append("  - 观看标准动作视频，注意关键姿势")
            report_lines.append("  - 放慢动作速度，确保每个位置都正确")
            report_lines.append("  - 加强核心肌群训练，提高稳定性")
        else:
            report_lines.append("△ 动作需要大量改进")
            report_lines.append("  - 建议从基础动作开始练习")
            report_lines.append("  - 考虑寻求专业教练指导")
            report_lines.append("  - 使用镜子自我纠正姿势")

        report_lines.append("")
        report_lines.append("=" * 70)

        report_text = "\n".join(report_lines)

        # 保存报告到文件
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"评估报告已保存到: {output_path}")

        # 显示报告
        print(report_text)

        return report_text

    def visualize_comparison(self, output_path="movement_comparison.png"):
        """可视化用户和标准动作的对比

        Args:
            output_path: 输出图像路径
        """
        # 选择几个关键关节进行可视化
        key_joints = ['left_knee', 'right_knee', 'left_hip', 'right_hip']

        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        axes = axes.flatten()

        for i, joint in enumerate(key_joints):
            if i < len(axes) and joint in self.std_aligned and joint in self.usr_aligned:
                ax = axes[i]

                # 获取对齐后的序列
                std_seq = self.std_aligned[joint]
                usr_seq = self.usr_aligned[joint]

                # 创建时间轴
                time_std = np.linspace(0, 100, len(std_seq))
                time_usr = np.linspace(0, 100, len(usr_seq))

                # 绘制曲线
                ax.plot(time_std, std_seq, 'b-', linewidth=2, label='标准动作', alpha=0.7)
                ax.plot(time_usr, usr_seq, 'r-', linewidth=2, label='用户动作', alpha=0.7)

                # 填充差异区域
                # 确保两个序列长度相同
                min_len = min(len(std_seq), len(usr_seq))
                if min_len > 0:
                    time_common = np.linspace(0, 100, min_len)
                    std_common = std_seq[:min_len]
                    usr_common = usr_seq[:min_len]
                    ax.fill_between(time_common, std_common, usr_common,
                                    where=std_common >= usr_common,
                                    interpolate=True, color='red', alpha=0.2, label='差异区域')
                    ax.fill_between(time_common, std_common, usr_common,
                                    where=std_common <= usr_common,
                                    interpolate=True, color='blue', alpha=0.2)

                # 设置图表属性
                ax.set_xlabel('时间 (%)', fontsize=10)
                ax.set_ylabel('角度 (°)', fontsize=10)
                ax.set_title(f'{joint} 角度对比', fontsize=12, fontweight='bold')
                ax.legend(loc='best')
                ax.grid(True, alpha=0.3)

                # 计算并显示RMSE
                if min_len > 0:
                    rmse = np.sqrt(np.mean((std_common - usr_common) ** 2))
                    ax.text(0.05, 0.95, f'RMSE: {rmse:.1f}°',
                            transform=ax.transAxes, fontsize=10,
                            verticalalignment='top',
                            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        # 调整布局
        plt.suptitle(f'{self.exercise_type} 动作对比分析', fontsize=16, fontweight='bold')
        plt.tight_layout()
        plt.savefig(output_path, dpi=150, bbox_inches='tight')

        print(f"对比图表已保存到: {output_path}")


def main():
    """主函数：完整的运动评估流程"""
    import argparse

    parser = argparse.ArgumentParser(description='运动评估系统')
    parser.add_argument('standard_video', help='标准动作视频路径')
    parser.add_argument('user_video', help='用户动作视频路径')
    parser.add_argument('--exercise_type', '-et', default='squat',
                        help='运动类型 (squat, pushup, lunge等, 默认: squat)')
    parser.add_argument('--output_dir', '-od', default='evaluation_results',
                        help='输出目录 (默认: evaluation_results)')
    parser.add_argument('--model_complexity', '-mc', type=int, default=1,
                        help='模型复杂度: 0=轻量, 1=中等, 2=重量级 (默认: 1)')

    args = parser.parse_args()

    # 创建输出目录
    if not os.path.exists(args.output_dir):
        os.makedirs(args.output_dir)

    try:
        print("=" * 60)
        print("运动评估系统")
        print("=" * 60)

        # 1. 处理标准视频
        print(f"\n1. 处理标准视频: {args.standard_video}")
        std_processor = VideoPoseProcessor(model_complexity=args.model_complexity)
        std_output_json = os.path.join(args.output_dir, 'standard_pose_data.json')
        std_data = std_processor.process_video(
            input_video_path=args.standard_video,
            output_json_path=std_output_json
        )
        std_processor.cleanup()

        # 2. 处理用户视频
        print(f"\n2. 处理用户视频: {args.user_video}")
        usr_processor = VideoPoseProcessor(model_complexity=args.model_complexity)
        usr_output_json = os.path.join(args.output_dir, 'user_pose_data.json')
        usr_data = usr_processor.process_video(
            input_video_path=args.user_video,
            output_json_path=usr_output_json
        )
        usr_processor.cleanup()

        # 3. 运动评估
        print(f"\n3. 执行运动评估")
        evaluator = MovementEvaluator(
            standard_data=std_data,
            user_data=usr_data,
            exercise_type=args.exercise_type
        )

        evaluation_results = evaluator.evaluate_movement()

        # 4. 生成报告
        print(f"\n4. 生成评估报告")
        report_path = os.path.join(args.output_dir, 'evaluation_report.txt')
        evaluator.generate_report(output_path=report_path)

        # 5. 可视化对比
        print(f"\n5. 生成可视化对比")
        viz_path = os.path.join(args.output_dir, 'movement_comparison.png')
        evaluator.visualize_comparison(output_path=viz_path)

        # 6. 保存完整评估结果
        results_path = os.path.join(args.output_dir, 'evaluation_results.json')
        with open(results_path, 'w', encoding='utf-8') as f:
            json.dump(evaluation_results, f, indent=2, ensure_ascii=False)

        print(f"\n✓ 评估完成！结果保存在: {args.output_dir}")
        print(f"  - 姿态数据: standard_pose_data.json, user_pose_data.json")
        print(f"  - 评估报告: evaluation_report.txt")
        print(f"  - 可视化图表: movement_comparison.png")
        print(f"  - 完整结果: evaluation_results.json")

    except Exception as e:
        print(f"\n✗ 处理过程中发生错误: {e}")
        import traceback
        traceback.print_exc()


def quick_example():
    """快速使用示例"""
    # 注意：这里需要替换为实际视频文件路径
    standard_video = "standard_squat.mp4"
    user_video = "user_squat.mp4"

    if not os.path.exists(standard_video):
        print(f"警告: 标准视频文件不存在: {standard_video}")
        print("请准备标准动作视频和用户动作视频")
        return

    if not os.path.exists(user_video):
        print(f"警告: 用户视频文件不存在: {user_video}")
        print("请准备标准动作视频和用户动作视频")
        return

    # 创建输出目录
    output_dir = "evaluation_results"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 1. 处理标准视频
    print("处理标准视频...")
    std_processor = VideoPoseProcessor(model_complexity=1)
    std_data = std_processor.process_video(
        input_video_path=standard_video,
        output_json_path=os.path.join(output_dir, 'standard_pose_data.json')
    )
    std_processor.cleanup()

    # 2. 处理用户视频
    print("\n处理用户视频...")
    usr_processor = VideoPoseProcessor(model_complexity=1)
    usr_data = usr_processor.process_video(
        input_video_path=user_video,
        output_json_path=os.path.join(output_dir, 'user_pose_data.json')
    )
    usr_processor.cleanup()

    # 3. 运动评估
    print("\n执行运动评估...")
    evaluator = MovementEvaluator(
        standard_data=std_data,
        user_data=usr_data,
        exercise_type="squat"
    )

    evaluation_results = evaluator.evaluate_movement()

    # 4. 生成报告
    print("\n生成评估报告...")
    evaluator.generate_report(output_path=os.path.join(output_dir, 'evaluation_report.txt'))

    print(f"\n评估完成！结果保存在: {output_dir}")


if __name__ == "__main__":
    # 使用命令行参数运行
    main()

    # 或者运行快速示例
    #quick_example()